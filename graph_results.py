import sys

def parse_results(file_path):
    """Parse results file and calculate improvements"""
    results = {}
    default_value = None
    
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            
            parts = line.split(': ')
            if len(parts) == 2:
                name = parts[0]
                value = abs(float(parts[1]))  # Convert to positive
                
                if name == 'default':
                    default_value = value
                else:
                    results[name] = value
    
    return default_value, results

def print_improvements(file_path):
    """Print default value and best improvement (minimum latency)"""
    default_value, results = parse_results(file_path)
    
    print(f"Default: {round(default_value,2)}")
    
    best_name = None
    best_value = float('inf')
    
    for name, value in results.items():
        if value < best_value:  # Find minimum latency
            best_value = value
            best_name = name
    
    if best_name:
        improvement = default_value - best_value
        improvement_pct = (improvement / default_value) * 100 if default_value != 0 else 0
        print(f"Best improvement: {best_name} - Value: {best_value:.2f}, Improvement: {improvement:.2f} ({improvement_pct:.2f}%)")

if __name__ == "__main__":

    file_path = "final_data/tpch/increase_data_size/22queries_13gb/test1.txt"
    file_path_2 = "final_data/tpch/increase_data_size/22queries_13gb/test2.txt"
    file_path_3 = "final_data/tpch/increase_data_size/22queries_13gb/test3.txt"
    
    print_improvements(file_path)
    print("\n" + "="*50 + "\n")
    print_improvements(file_path_2)
    print("\n" + "="*50 + "\n")
    print_improvements(file_path_3)
