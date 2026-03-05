from knob_config.parse_knob_config import get_knobs
import os 
import json
import argparse
import time
from config import parse_config
import os
from Database import Database
from workload_executor import workload_executor
import utils

label_mapper_s1 = {
    '00% to 10%': 0,
    '10% to 20%': 1,
    '20% to 30%': 2,
    '30% to 40%': 3,
    '40% to 50%': 4,
    '50% to 60%': 5,
    '60% to 70%': 6,
    '70% to 80%': 7,
    '80% to 90%': 8,
    '90% to 100%': 9
}

label_mapper_s2 = {
    'extremely low': 0,
    'very low': 1,
    'low': 2, 
    'slightly low': 3,
    'middle': 4,
    'slightly high': 5,
    'high': 6,
    'very high': 7,
    'extremyly high': 8
}


rename = {
    "autovacuum_delay": "autovacuum_vacuum_cost_delay",
    "autovacuum_limit": "autovacuum_vacuum_cost_limit",
    "autovacuum_page_dirty": "vacuum_cost_page_dirty",
    "autovacuum_page_hit": "vacuum_cost_page_hit",
    "autovacuum_page_miss": "vacuum_cost_page_miss",
    "autovacuum_max_wal_senders": "max_wal_senders",
}

def reset_postgres():
    print("Resetting PostgreSQL...")
    os.system('bash scripts/recover_postgres.sh')
    time.sleep(3)
    print("PostgreSQL reset complete.")

def convert_labels_to_numeric(knobs_detail, config_dict ):

    # rename the keys in config_dict according to rename dict
    for old_name, new_name in rename.items():
        if old_name in config_dict:
            config_dict[new_name] = config_dict.pop(old_name)
    out = {}
    
    for index, knob_name in enumerate(config_dict.keys()):
        # skip if knob_name not in knobs_detail
        if knob_name not in knobs_detail:
            print(f"Warning: {knob_name} not found in knob details, skipping...")
            continue
        detail = knobs_detail[knob_name]

        label_value = config_dict[knob_name]

        # if range is 0, use default
        if detail['max'] == detail['min']:
            out[knob_name] = detail['default']
        else:
            # determine which mapper to use: s1 (10 buckets) or s2 (9 buckets)
            if label_value in label_mapper_s1:
                divisor, bucket = 10, label_mapper_s1[label_value]
            else:
                divisor, bucket = 9, label_mapper_s2[label_value]
            
            length = (detail['max'] - detail['min']) / divisor
            numeric = length * bucket + length / 2 + detail['min']
            out[knob_name] = int(numeric) if detail['type'] == 'integer' else float(numeric)
        print(f"Converted {knob_name}: {label_value} to {numeric}")
    
    return out

def default_run(workload_file, db, executor):
        """Run the default configuration"""

        print(f"Running default configuration for workload")

        # reset postgres
        reset_postgres()

        # reset inner metrics
        print("Resetting inner metrics...")
        db.reset_inner_metrics()

        # run the workload with default configuration
        total_time = executor.run_config(config=None, workload_file=workload_file)
        print(f"Default configuration run complete for workload")
        
        print(f"-----------------Default Total Time: {total_time}--------------------")
        return total_time

def apply_configuration_and_get_metrics(config, db, executor):
    # reset postgres
    reset_postgres()
    
    # run config 
    total_time = executor.run_config(config=config, workload_file='tpch_22.sql')

    print(f"-----------------Total Time: {total_time}--------------------")
    return total_time



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', type=str, default='localhost', help='the database host')
    parser.add_argument('--database', type=str, help='workload file')
    cmd = parser.parse_args()
    start_time = time.time()
    print(f"Start time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(start_time))}")
    print(f'Unix Start time: {start_time}')
    # Load configuration file
    args = parse_config.parse_args("config/config.ini")
    # print(args)
    # args['benchmark_config']['workload_path'] = 'SuperWG/res/gpt_workloads/' + cmd.workload
    args['tuning_config']['offline_sample'] += cmd.host
    knobs_detail = get_knobs('knob_config/knob_config.json')

    db = Database(config=args, path=args['tuning_config']['knob_config'])
    executor = workload_executor(args, utils.get_logger(args['tuning_config']['log_path']), "training_records.log", internal_metrics=None)

    inference_results_folder = 'final_data/tpch/increase_data_size/22queries_10gb/inference_test3'

    results_list = []

    # run default configuration
    total_time = default_run('tpch_22.sql', db, executor)
    results_list.append(("default", total_time))
    print("Default configuration run complete.")

    # get each json file in the folder
    files = os.listdir(inference_results_folder)
    files = [f for f in files if f.endswith('.json')]
    print(f"Found {len(files)} files in {inference_results_folder}")

    # convert each file to numeric 
    for file in files:
        # convert the json file to a dict
        with open(os.path.join(inference_results_folder, file), 'r') as f:
            config_dict = json.load(f)
            print(f"Processing file: {file}")
            out = convert_labels_to_numeric(knobs_detail, config_dict)
            # run configuration and get the metrics
            metric = apply_configuration_and_get_metrics(out, db, executor)
            results_list.append((file, metric))
    
    # sort the results_list by file name
    results_list = sorted(results_list, key=lambda x: x[0])
    
    # save the results to a file
    with open('test3.txt', 'w') as f:
        for file, total_time in results_list:
            f.write(f"{file}: {total_time}\n")
    
    end_time = time.time()
    print(f"End time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(end_time))}")
    print(f"Unix End time: {end_time}")
    print(f"Duration: {end_time - start_time:.2f} seconds")

if __name__ == "__main__":
    main()