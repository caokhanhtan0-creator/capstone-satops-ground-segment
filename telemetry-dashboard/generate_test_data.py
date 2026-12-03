import os
import csv
from datetime import datetime, timezone

base_dir = os.path.dirname(os.path.abspath(__file__))
test_data_dir = os.path.join(base_dir, "test_data")
os.makedirs(test_data_dir, exist_ok=True)

headers = ["timestamp", "callsign", "vbat_v", "obc_temp_c", "uptime_s", "reset_count"]

# 1. empty.csv
with open(os.path.join(test_data_dir, "empty.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)

# 2. single_row.csv
with open(os.path.join(test_data_dir, "single_row.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerow(["unknown", "ROBUSTA-1U FX6FRB", 4.04, 0.0, 1062664, 6])

# 3. fault_out_of_range.csv
with open(os.path.join(test_data_dir, "fault_out_of_range.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerow(["unknown", "ROBUSTA-1U FX6FRB", 2.50, 0.0, 1062664, 6])

# 4. fault_marginal.csv
with open(os.path.join(test_data_dir, "fault_marginal.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerow(["unknown", "ROBUSTA-1U FX6FRB", 3.50, 0.0, 1062664, 6])

# 5. missing_column.csv
with open(os.path.join(test_data_dir, "missing_column.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["timestamp", "callsign", "obc_temp_c", "uptime_s", "reset_count"])
    writer.writerow(["unknown", "ROBUSTA-1U FX6FRB", 0.0, 1062664, 6])

# 6. corrupt_cells.csv
with open(os.path.join(test_data_dir, "corrupt_cells.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerow(["unknown", "ROBUSTA-1U FX6FRB", "ERR", "", 1062664, 6])

# 7. fresh_timestamp.csv
now_utc_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
with open(os.path.join(test_data_dir, "fresh_timestamp.csv"), "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerow([now_utc_str, "ROBUSTA-1U FX6FRB", 4.04, 0.0, 1062664, 6])

print(f"Test datasets regenerated successfully in: {test_data_dir}")