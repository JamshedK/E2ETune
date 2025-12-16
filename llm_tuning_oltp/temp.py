import os
import json

# Directories
internal_metrics_dir = 'internal_metrics'
output_dir = 'prompts_metrics_unformatted'

# Create output directory
os.makedirs(output_dir, exist_ok=True)

# Get all internal metrics files
metrics_files = [f for f in os.listdir(internal_metrics_dir) if f.endswith('_internal_metrics.json')]

print(f"Found {len(metrics_files)} internal metrics files")

for metrics_file in metrics_files:
    # Load internal metrics
    with open(os.path.join(internal_metrics_dir, metrics_file), 'r') as f:
        metrics = json.load(f)
    
    # Create prompt with raw metrics (no k, million formatting)
    prompt_data = {
        "system": "You are an expert database tuning assistant. Your task is to analyze internal database metrics and select the optimal configuration buckets (percentage ranges) for various knobs to maximize performance.",
        "instruction": "Based on the provided internal metrics, predict the best configuration knobs. You MUST output the result as a valid JSON object. The keys should be the database configuration knobs, and the values should be the recommended percentage ranges (e.g., '10-20%'). Do not provide any explanations or additional text.",
        "input": json.dumps(metrics, indent=2),  # Raw metrics as JSON string
        "meta": {
            "workload_name": metrics_file.replace('_internal_metrics.json', ''),
        }
    }
    
    # Save to output directory
    output_file = metrics_file.replace('_internal_metrics.json', '_prompt.json')
    with open(os.path.join(output_dir, output_file), 'w') as f:
        json.dump(prompt_data, f, indent=2)
    
    print(f"Created: {output_file}")

print(f"\nDone! Saved {len(metrics_files)} prompts to {output_dir}")
