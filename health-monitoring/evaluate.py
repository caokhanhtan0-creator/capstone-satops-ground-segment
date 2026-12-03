import os
import pandas as pd
from health_check import run_health_checks, load_config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

def evaluate_run(data_dir=None, csv_filename="anomalous.csv", answer_key_filename="answer_key.csv"):
    """
    Evaluates health_check performance against answer_key.csv with strict windowing,
    false alarm counting, decoy handling, and optional folder path support.
    """
    base, thresh = load_config()
    
    # Resolve paths supporting both direct filename or folder path
    if data_dir:
        data_path = os.path.join(data_dir, csv_filename)
        # Look for answer_key in data_dir first, fallback to BASE_DIR
        key_path = os.path.join(data_dir, answer_key_filename)
        if not os.path.exists(key_path):
            key_path = os.path.join(BASE_DIR, answer_key_filename)
    else:
        data_path = os.path.join(BASE_DIR, csv_filename)
        key_path = os.path.join(BASE_DIR, answer_key_filename)
    
    if not os.path.exists(data_path):
        print(f"[Error] Dataset not found: {data_path}")
        return
    if not os.path.exists(key_path):
        print(f"[Error] Answer key not found: {key_path}")
        return
    
    df = pd.read_csv(data_path)
    answer_key = pd.read_csv(key_path)
    
    # Run the health monitoring checks
    flags = run_health_checks(df, base, thresh)
    
    results = []
    covered_flag_indices = set()
    
    for idx, row in answer_key.iterrows():
        event_id = row.get('event_id', f"EV-{idx+1:02d}")
        event_type = row.get('event_type', row.get('type', 'Unknown'))
        channel_raw = str(row.get('channel', 'unknown'))
        target_channels = [c.strip() for c in channel_raw.split(',')]
        
        is_real = row.get('is_real_anomaly', True)
        if isinstance(is_real, str):
            is_real = is_real.lower() in ['true', '1', 'yes']
            
        start_col = next((col for col in ['start_time', 'injection_time', 'true_start'] if col in row), None)
        end_col = next((col for col in ['end_time', 'true_end'] if col in row), None)
        
        if not start_col:
            continue
            
        true_start = pd.to_datetime(row[start_col])
        true_end = pd.to_datetime(row[end_col]) if end_col and pd.notna(row[end_col]) else true_start + pd.Timedelta(hours=2)
        
        if not flags.empty and 'timestamp' in flags.columns:
            flags['dt'] = pd.to_datetime(flags['timestamp'])
            
            # Match flags belonging to target channels within the event window (plus a small grace window)
            grace_end = true_end + pd.Timedelta(minutes=30)
            match_mask = (
                flags['channel'].isin(target_channels) & 
                (flags['dt'] >= true_start) & 
                (flags['dt'] <= grace_end)
            )
            match_flags = flags[match_mask]
            
            if not match_flags.empty:
                first_det = match_flags['dt'].min()
                latency_min = int((first_det - true_start).total_seconds() / 60)
                
                if is_real:
                    status = "CAUGHT"
                else:
                    status = "FALSE POSITIVE (Decoy flagged)"
                    
                # Mark these flag indices as covered
                for f_idx in match_flags.index:
                    covered_flag_indices.add(f_idx)
            else:
                if is_real:
                    first_det = "N/A"
                    latency_min = "N/A"
                    status = "MISSED"
                else:
                    first_det = "N/A"
                    latency_min = "N/A"
                    status = "CORRECTLY IGNORED"
        else:
            if is_real:
                first_det = "N/A"
                latency_min = "N/A"
                status = "MISSED"
            else:
                first_det = "N/A"
                latency_min = "N/A"
                status = "CORRECTLY IGNORED"
        
        results.append({
            "Event ID": event_id,
            "Type": event_type,
            "Channel": channel_raw,
            "True Start": str(true_start),
            "First Detection": str(first_det) if first_det != "N/A" else "N/A",
            "Latency (min)": latency_min,
            "Status": status
        })
        
    # Calculate false alarms (flags falling outside all event windows)
    total_flags = len(flags) if not flags.empty and 'timestamp' in flags.columns else 0
    false_alarms_count = total_flags - len(covered_flag_indices)
    
    res_df = pd.DataFrame(results)
    print(f"\n==================================================")
    print(f" EVALUATION REPORT: {csv_filename}")
    print(f"==================================================")
    print(res_df.to_string(index=False))
    print(f"--------------------------------------------------")
    print(f" Total Generated Flags: {total_flags}")
    print(f" False Alarms (Outside Event Windows): {false_alarms_count}")
    print(f"==================================================\n")
    return res_df

if __name__ == "__main__":
    import sys
    # Support command-line argument for folder path if provided
    folder_arg = sys.argv[1] if len(sys.argv) > 1 else None
    evaluate_run(data_dir=folder_arg, csv_filename="anomalous.csv", answer_key_filename="answer_key.csv")