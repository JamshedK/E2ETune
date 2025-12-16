import os
import json
import glob

def get_performance_stats(runhistory_path):
    """
    Get starting performance, best performance from runhistory.
    Cost is negative QPS, so we negate it to get positive throughput.
    """
    with open(runhistory_path, 'r') as f:
        data = json.load(f)
    
    runs = data['data']
    
    if not runs:
        return None
    
    # First run is the starting/default performance
    # run structure: [[conf_id, ...], [cost, time, status, ...]]
    starting_cost = runs[0][1][0]
    starting_perf = -starting_cost  # Negate to get positive throughput
    
    # Find best performance (minimum cost = maximum throughput)
    best_cost = float('inf')
    for run in runs:
        cost = run[1][0]
        if cost < best_cost:
            best_cost = cost
    
    best_perf = -best_cost  # Negate to get positive throughput
    
    # Calculate improvement
    if starting_perf > 0:
        improvement = ((best_perf - starting_perf) / starting_perf) * 100
    else:
        improvement = 0
    
    return {
        'starting_perf': starting_perf,
        'best_perf': best_perf,
        'improvement_pct': improvement
    }


def process_benchmark(data_dir, benchmark_name, num_workloads=13):
    """Process first num_workloads workloads for a benchmark."""
    results = []
    
    # Get all workload directories
    all_dirs = [d for d in os.listdir(data_dir) if d.endswith('_smac_output')]
    
    # Sort by config number to get first 13
    def get_config_num(dirname):
        # sample_ycsb_config0_smac_output -> 0
        try:
            base = dirname.replace('_smac_output', '')
            num = int(base.split('config')[-1])
            return num
        except:
            return 999
    
    all_dirs.sort(key=get_config_num)
    
    # Take first num_workloads
    workload_dirs = all_dirs[:num_workloads]
    
    print(f"\n{'='*60}")
    print(f"Benchmark: {benchmark_name.upper()}")
    print(f"{'='*60}")
    print(f"{'Workload':<40} {'Start':>12} {'Best':>12} {'Improvement':>12}")
    print(f"{'-'*40} {'-'*12} {'-'*12} {'-'*12}")
    
    for workload_dir in workload_dirs:
        # Find runhistory.json
        runs = glob.glob(os.path.join(data_dir, workload_dir, 'run_*'))
        if not runs:
            print(f"No run directory found in {workload_dir}")
            continue
        
        runhistory_path = os.path.join(runs[0], 'runhistory.json')
        
        if not os.path.exists(runhistory_path):
            print(f"Runhistory not found: {runhistory_path}")
            continue
        
        stats = get_performance_stats(runhistory_path)
        if stats:
            workload_name = workload_dir.replace('_smac_output', '')
            print(f"{workload_name:<40} {stats['starting_perf']:>12.2f} {stats['best_perf']:>12.2f} {stats['improvement_pct']:>11.2f}%")
            results.append(stats)
    
    # Calculate averages
    if results:
        avg_starting = sum(r['starting_perf'] for r in results) / len(results)
        avg_best = sum(r['best_perf'] for r in results) / len(results)
        avg_improvement = sum(r['improvement_pct'] for r in results) / len(results)
        
        print(f"{'-'*40} {'-'*12} {'-'*12} {'-'*12}")
        print(f"{'AVERAGE':<40} {avg_starting:>12.2f} {avg_best:>12.2f} {avg_improvement:>11.2f}%")
        
        return {
            'benchmark': benchmark_name,
            'num_workloads': len(results),
            'avg_starting_perf': avg_starting,
            'avg_best_perf': avg_best,
            'avg_improvement_pct': avg_improvement,
            'workload_results': results
        }
    
    return None


def main():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # Define workloads to process
    workloads = [
        {'data_dir': 'ycsb_data', 'name': 'ycsb'},
        {'data_dir': 'tpcc_data', 'name': 'tpcc'},
        {'data_dir': 'smallbank', 'name': 'smallbank'},
        {'data_dir': 'twitter', 'name': 'twitter'},
        {'data_dir': 'wikipedia', 'name': 'wikipedia'}
    ]
    
    all_results = []
    
    for workload in workloads:
        data_dir = os.path.join(base_dir, workload['data_dir'])
        
        if os.path.exists(data_dir):
            result = process_benchmark(data_dir, workload['name'], num_workloads=13)
            if result:
                all_results.append(result)
        else:
            print(f"\nSkipping {workload['name']} - directory not found: {data_dir}")
    
    # Print overall summary
    print(f"\n{'='*60}")
    print("OVERALL SUMMARY")
    print(f"{'='*60}")
    print(f"{'Benchmark':<15} {'Workloads':>10} {'Avg Start':>12} {'Avg Best':>12} {'Avg Improv':>12}")
    print(f"{'-'*15} {'-'*10} {'-'*12} {'-'*12} {'-'*12}")
    
    for r in all_results:
        print(f"{r['benchmark']:<15} {r['num_workloads']:>10} {r['avg_starting_perf']:>12.2f} {r['avg_best_perf']:>12.2f} {r['avg_improvement_pct']:>11.2f}%")
    
    # Save results to JSON
    output_file = os.path.join(base_dir, 'performance_report', 'smac_performance_results.json')
    with open(output_file, 'w') as f:
        json.dump(all_results, f, indent=2)
    print(f"\nResults saved to: {output_file}")


if __name__ == "__main__":
    main()