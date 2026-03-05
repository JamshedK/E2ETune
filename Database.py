import paramiko
import psycopg2
from knob_config.parse_knob_config import get_knobs
import os
import json
import subprocess
import time

class Database:
    def __init__(self, config, path):
        self.host = config['database_config']['host']
        self.port = int(config['database_config']['port'])
        self.database = config['database_config']['database']
        self.user = config['database_config']['user']
        self.password = config['database_config']['password']
        self.data_path = config['database_config']['data_path']
        self.knobs = get_knobs(path)

    def get_conn(self, max_retries=3):
        print(f"Connecting to PostgreSQL at {self.host}:{self.port} with database {self.database}")
        """Get PostgreSQL connection with retry logic"""
        for attempt in range(max_retries):
            try:
                conn = psycopg2.connect(
                    database=self.database,
                    user=self.user,
                    password=self.password,
                    host=self.host,
                    port=int(self.port),
                    connect_timeout=10  # Add timeout
                )
                if attempt > 0:
                    print(f"Connection successful on attempt {attempt + 1}")
                return conn
                
            except psycopg2.OperationalError as e:
                print(f"Connection attempt {attempt + 1} failed: {e}")
                if attempt < max_retries - 1:
                    print(f"Retrying in 2 seconds... ({attempt + 2}/{max_retries})")
                    time.sleep(2)
            # Don't raise here - let it continue to auto.conf removal
                
            except Exception as e:
                print(f"Unexpected error on attempt {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    print(f"Retrying in 2 seconds... ({attempt + 2}/{max_retries})")
                    time.sleep(2)
            # Don't raise here - let it continue to auto.conf removal
    
        # If we reach here, all 3 attempts failed
        print(f"All {max_retries} connection attempts failed. Removing auto.conf and trying once more...")
        self.remove_auto_conf()

        # wait for 2 seconds
        time.sleep(2)
        
        # Try one more time after removing auto.conf
        try:
            print("Attempting final connection after removing auto.conf...")
            conn = psycopg2.connect(
                database=self.database,
                user=self.user,
                password=self.password,
                host=self.host,
                port=int(self.port),
                connect_timeout=10
            )
            print("✅ Connection successful after removing auto.conf!")
            return conn
        except Exception as e:
            print(f"❌ Final connection attempt failed even after removing auto.conf: {e}")
            raise Exception(f"Could not establish database connection after {max_retries + 1} attempts and auto.conf removal: {e}")

    def fetch_knob(self):
        conn = self.get_conn()
        knobs = {}
        cursor = conn.cursor()
        for knob in self.knobs:
            sql = "SELECT name, setting FROM pg_settings WHERE name='{}'".format(knob)
            cursor.execute(sql)
            result = cursor.fetchall()
            for s in result:
                knobs[knob] = float(s[1])
        cursor.close()
        conn.close()
        return knobs

    def fetch_knob(self):
        conn = self.get_conn()
        knobs = {}
        cursor = conn.cursor()
        for knob in self.knobs:
            sql = "SELECT name, setting FROM pg_settings WHERE name='{}'".format(knob)
            cursor.execute(sql)
            result = cursor.fetchall()
            for s in result:
                knobs[knob] = float(s[1])
        cursor.close()
        conn.close()
        return knobs
    
    def extract_query_plans(self, workload_queries):
        """
        Extract query plans for a list of SQL queries
        """
        workload_queries = workload_queries[:44]  # Limit to first 44 queries
        conn = self.get_conn()
        cursor = conn.cursor()
        plans = []
        for i, query in enumerate(workload_queries):
            try:
                # Skip non-SELECT statements (EXPLAIN only works on DML)
                if not query.strip().upper().startswith('SELECT'):
                    print(f"Skipping non-SELECT query {i+1}/{len(workload_queries)}")
                    continue
                
                print(f"Processing query {i+1}/{len(workload_queries)}")

                # Add EXPLAIN (FORMAT JSON) to get the plan
                explain_query = f"EXPLAIN (FORMAT JSON) {query}"
                cursor.execute(explain_query)
                result = cursor.fetchone()
                
                # Extract the plan from EXPLAIN output
                # EXPLAIN returns [{"Plan": {...}}]
                plan_json = result[0][0]  
                
                # Store in format expected by bin_data.py
                plans.append({
                    "Plan": plan_json,
                    "query": query.strip(),
                    "query_id": i
                })
                
            except Exception as e:
                print(f"Error processing query {i+1}: {e}")
                print(f"Query: {query[:100]}...")  # Show first 100 chars
                conn.rollback()  # Reset transaction state after error
                continue
        
        cursor.close()
        conn.close()
        
        print(f"Successfully extracted {len(plans)} query plans")
        return plans
        

    def save_workload_plans(self, workload_path, workload_name):
            # If workload_queries is a file path, read the queries from it
        if isinstance(workload_path, str) and workload_path.endswith('.sql'):
            with open(workload_path, 'r') as f:
                sql_content = f.read()
                # Split by a single line break to get individual queries and ignore comments
                workload_queries = [line.strip() for line in sql_content.split('\n') if line.strip() and not line.strip().startswith('--')]
        # Extract query plans and save them in a JSON file
        plans = self.extract_query_plans(workload_queries)
        
        if plans:
            os.makedirs("query_plans", exist_ok=True)
            # create an output file with workload_name
            output_file = os.path.join("query_plans", f"{workload_name}.json")
            with open(output_file, 'w') as f:
                json.dump(plans, f, indent=2)
            print(f"Saved {len(plans)} query plans to {output_file}")
        else:
            print("No plans to save")
        
        return plans
    
    def reset_inner_metrics(self):
        """
        Reset internal metrics in PostgreSQL
        """
        conn = self.get_conn()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT pg_stat_reset();")
            cursor.execute("SELECT pg_stat_reset_shared('bgwriter');")  # Reset background writer stats
            conn.commit()
            print("Internal metrics reset successfully.")
        except Exception as e:
            print(f"Error resetting internal metrics: {e}")
        finally:
            cursor.close()
            conn.close()
            
    
    def fetch_inner_metrics(self):
        """
        Fetch internal metrics from PostgreSQL as a JSON dictionary
        """
        metrics = {}
        conn = self.get_conn()
        cursor = conn.cursor()
        print(f'-----Fetching inner metrics for {self.database}-----')
        try:
            # Standard database metrics
            database_stats_sql = """
            SELECT 
                COALESCE(SUM(xact_commit), 0),
                COALESCE(SUM(xact_rollback), 0),
                COALESCE(SUM(blks_read), 0),
                COALESCE(SUM(blks_hit), 0),
                COALESCE(SUM(tup_returned), 0),
                COALESCE(SUM(tup_fetched), 0),
                COALESCE(SUM(tup_inserted), 0),
                COALESCE(SUM(conflicts), 0),
                COALESCE(SUM(tup_updated), 0),
                COALESCE(SUM(tup_deleted), 0)
            FROM pg_stat_database 
            WHERE datname = %s;
            """
        
            cursor.execute(database_stats_sql, (self.database,))
            result = cursor.fetchone()
            
            # Map results to meaningful names
            metrics.update({
                "xact_commit": float(result[0]),
                "xact_rollback": float(result[1]),
                "blks_read": float(result[2]),
                "blks_hit": float(result[3]),
                "tup_returned": float(result[4]),
                "tup_fetched": float(result[5]),
                "tup_inserted": float(result[6]),
                "conflicts": float(result[7]),
                "tup_updated": float(result[8]),
                "tup_deleted": float(result[9])
            })
            
            # Disk read count (accurate)
            disk_read_sql = """
            SELECT 
                COALESCE(SUM(
                    COALESCE(heap_blks_read, 0) +
                    COALESCE(idx_blks_read, 0) +
                    COALESCE(toast_blks_read, 0) +
                    COALESCE(tidx_blks_read, 0)
                ), 0) as disk_read_count
            FROM pg_statio_all_tables;
            """
            
            cursor.execute(disk_read_sql)
            result = cursor.fetchone()
            metrics["disk_read_count"] = float(result[0])
            
            # Disk write count (from background writer)
            bgwriter_sql = """
            SELECT 
                buffers_checkpoint + buffers_clean + buffers_backend as disk_write_count
            FROM pg_stat_bgwriter;
            """
            
            cursor.execute(bgwriter_sql)
            result = cursor.fetchone()
            metrics["disk_write_count"] = float(result[0])
            
            # Calculate bytes from block counts
            metrics["disk_read_bytes"] = metrics["disk_read_count"] * 8192  # 8KB per block
            metrics["disk_write_bytes"] = metrics["disk_write_count"] * 8192  # 8KB per block
            
            print(f"Fetched {len(metrics)} internal metrics")
            print("Internal metrics:", metrics)
            
        except Exception as e:
            print(f"Error fetching internal metrics: {e}")
            # Return empty metrics with default values
            metrics = {
                "xact_commit": 0.0, "xact_rollback": 0.0, "blks_read": 0.0, "blks_hit": 0.0,
                "tup_returned": 0.0, "tup_fetched": 0.0, "tup_inserted": 0.0, "conflicts": 0.0,
                "tup_updated": 0.0, "tup_deleted": 0.0, "disk_read_count": 0.0, "disk_write_count": 0.0,
                "disk_read_bytes": 0.0, "disk_write_bytes": 0.0
            }
        
        finally:
            cursor.close()
            conn.close()
        
        return metrics    

    def fetch_inner_metric_old(self):
        state_list = []
        conn = self.get_conn()
        cursor = conn.cursor()

        # 1: Cache hit rate
        cache_hit_rate_sql = "select blks_hit / (blks_read + blks_hit + 0.001) " \
                             "from pg_stat_database " \
                             "where datname = '{}';".format("benchbase")

        # 2: Concurrent user count
        concurrent_users = """
        SELECT
            count(DISTINCT usename)
        AS
            concurrent_users
        FROM
            pg_stat_activity
        WHERE
            state = 'active';
        """

        # 3: Lock wait count
        lock = """
        SELECT
            count(*) AS lock_wait_count
        FROM
            pg_stat_activity
        WHERE waiting = true;
        """

        # 4: Error rate
        error_rate = """
        SELECT
            (sum(xact_rollback) + sum(conflicts) + sum(deadlocks)) / (sum(xact_commit) + sum(xact_rollback) + sum(conflicts) + sum(deadlocks)) AS error_rate
        FROM
            pg_stat_database;
        """

        # 5-6: Logical reads per second and physical reads per second
        read = """
        SELECT
            logical_reads / (extract(epoch from now() - stats_reset)) AS logical_reads_per_second,
            physical_reads / (extract(epoch from now() - stats_reset)) AS physical_reads_per_second
        FROM (
            SELECT
                sum(tup_returned + tup_fetched) AS logical_reads,
                sum(blks_read) AS physical_reads,
                max(stats_reset) AS stats_reset
            FROM
                pg_stat_database
            ) subquery;
        """

        # 7: Active session count
        active_session = """
        SELECT
            count(*) AS active_session
        FROM
            pg_stat_activity;
        """

        # 8: Transactions committed per second
        transactions_per_second = """
        SELECT
            total_commits / (extract(epoch from now() - max_stats_reset)) AS transactions_per_second
        FROM (
            SELECT
            sum(xact_commit) AS total_commits,
            max(stats_reset) AS max_stats_reset
        FROM
            pg_stat_database
            ) subquery;
        """

        # 9-11: Rows scanned, updated, and deleted per second
        tup = """
        SELECT
            rows_scanned / (extract(epoch from now() - max_stats_reset)) AS rows_scanned_per_second,
            rows_updated / (extract(epoch from now() - max_stats_reset)) AS rows_updated_per_second,
             rows_deleted / (extract(epoch from now() - max_stats_reset)) AS rows_deleted_per_second
        FROM (
            SELECT
            sum(tup_returned) AS rows_scanned,
            sum(tup_updated) AS rows_updated,
            sum(tup_deleted) AS rows_deleted,
            max(stats_reset) AS max_stats_reset
            FROM
             pg_stat_database
            ) subquery;
        """

        try:
            # Execute 1: Cache hit rate
            cursor.execute(cache_hit_rate_sql)
            result = cursor.fetchall()
            for s in result:
                state_list.append(float(s[0]))
            # print('cache_hit_rate_sql: ', state_list)

            # Execute 2: Concurrent user count
            cursor.execute(concurrent_users)
            result = cursor.fetchall()
            state_list.append(float(result[0][0]))
            # print('Concurrent user count: ', state_list)

            # Execute 3: Lock wait count (commented out)
            # cursor.execute(lock)
            # result = cursor.fetchall()
            # state_list.append(float(result[0][0]))
            # print('Lock wait count: ', state_list)

            # Execute 4: Error rate
            cursor.execute(error_rate)
            result = cursor.fetchall()
            state_list.append(float(result[0][0]))
            # print('Error rate: ', state_list)

            # Execute 5: Logical reads and physical reads per second
            cursor.execute(read)
            result = cursor.fetchall()
            # print(result)
            for i in result[0]:
                state_list.append(float(i))
            # print('Logical and physical reads: ', state_list)

            # Execute 6: Active session count
            cursor.execute(active_session)
            result = cursor.fetchall()
            # print(result)
            state_list.append(float(result[0][0]))
            # print('Active sessions: ', state_list)

            # Execute 7: Transactions committed per second
            cursor.execute(transactions_per_second)
            result = cursor.fetchall()
            # print(result)
            state_list.append(float(result[0][0]))
            # print('Transactions per second: ', state_list)

            # Execute 8: Rows scanned, updated, and deleted per second
            cursor.execute(tup)
            result = cursor.fetchall()
            for i in result[0]:
                state_list.append(float(i))

            cursor.close()
            conn.close()
        except Exception as error:
            print(error)
        for i in range(len(state_list)):
            # print(i)
            state_list[i] = float(state_list[i])
        return state_list

    def change_knob(self, knobs):
        """
        Apply knob changes without SSH - PostgreSQL only
        """
        print('Change knob function called...')
        flag = True
        conn = self.get_conn()
        cursor = conn.cursor()
        # enable autocommit
        conn.autocommit = True
        try:
            for knob in knobs:
                val = knobs[knob]
                
                # Convert value to appropriate type
                if self.knobs[knob]['type'] == 'integer':
                    val = int(val)
                elif self.knobs[knob]['type'] == 'real':
                    val = float(val)
                
                try:
                    # Use ALTER SYSTEM to change configuration
                    sql = "ALTER SYSTEM SET {} = %s;".format(knob)
                    cursor.execute(sql, (val,))
                    print(f"Set {knob} = {val}")
                    
                except Exception as error:
                    print(f"Error setting {knob} = {val}: {error}")
                    flag = False
            
            # Reload configuration
            
            
            if flag:
                print('Applied knobs successfully!')
                restart_success = self.restart_db()
                if restart_success:
                    print('Database restarted successfully after applying knobs.')
                else:
                    print('Failed to restart database after applying knobs.')
            else:
                print('Some knobs failed to apply')
                
        except Exception as error:
            print(f"Error applying knobs: {error}")
            flag = False
        finally:
            cursor.close()
            conn.close()
        
        return flag
    
    def restart_db(self):
        """
        Simple restart of PostgreSQL 14 using pg_ctlcluster
        """
        try:
            print("Stopping PostgreSQL 14...")
            subprocess.run(['sudo', 'pg_ctlcluster', '14', 'main', 'stop'], 
                        check=True, timeout=30)
            
            time.sleep(2)  # Wait a moment
            
            print("Starting PostgreSQL 14...")
            result = subprocess.run(['sudo', 'pg_ctlcluster', '14', 'main', 'start'], 
                                capture_output=True, text=True, timeout=30)
            
            if result.returncode != 0:
                print("Start failed, removing auto.conf and retrying...")
                # Remove auto.conf file
                self.remove_auto_conf()

                # wait for 1 second
                time.sleep(1)

                # Try starting again
                subprocess.run(['sudo', 'pg_ctlcluster', '14', 'main', 'start'], 
                            check=True, timeout=30)
            
            print("PostgreSQL 12 restarted successfully!")
            return True
            
        except Exception as e:
            print(f"Failed to restart PostgreSQL: {e}")
            return False
        
    def remove_auto_conf(self):
        auto_conf_path = "/var/lib/postgresql/12/main/postgresql.auto.conf"
        try:
            # Use -f flag to force removal (no error if file doesn't exist)
            subprocess.run(['sudo', 'rm', '-f', auto_conf_path], check=True)
            print("Removed postgresql.auto.conf file (if it existed).")
        except subprocess.CalledProcessError as e:
            print(f"Error removing postgresql.auto.conf: {e}")
            raise e


