from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd

# Determine script location and resolve path to stage1.csv
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent if SCRIPT_DIR.name == "anomaly-scenario" else SCRIPT_DIR

STAGE1_CANDIDATES = [
    SCRIPT_DIR / "stages" / "stage1.csv",
    SCRIPT_DIR / "stage1.csv",
    REPO_ROOT / "anomaly-scenario" / "stages" / "stage1.csv",
]

file_path = next((p for p in STAGE1_CANDIDATES if p.exists()), None)
if file_path is None:
    raise FileNotFoundError(
        "Could not find stage1.csv. Ensure the file is placed in stages/."
    )

print(f"Loading telemetry data from: {file_path}")
df_stage1 = pd.read_csv(file_path)

if "timestamp" in df_stage1.columns:
    df_stage1["timestamp"] = pd.to_datetime(df_stage1["timestamp"])
    df_stage1.set_index("timestamp", inplace=True)

print("\n=== STAGE 1 TELEMETRY SUMMARY ===")
print(f"Total Samples: {len(df_stage1)}")
print(f"Channels: {list(df_stage1.columns)}\n")

num_cols = len(df_stage1.columns)
fig, axes = plt.subplots(num_cols, 1, figsize=(14, 2.2 * num_cols), sharex=True)

if num_cols == 1:
    axes = [axes]

for i, col in enumerate(df_stage1.columns):
    axes[i].plot(df_stage1.index, df_stage1[col], label=col, color="tab:blue")
    axes[i].set_ylabel(col, fontsize=9)
    axes[i].grid(True, linestyle="--", alpha=0.6)
    axes[i].legend(loc="upper right", fontsize=8)

plt.suptitle(
    "Comprehensive Telemetry Analysis - Stage 1 (00:00:00 - 05:59:00)",
    fontsize=14,
    y=0.995,
)
plt.tight_layout()

# Save plot artifact for reporting
output_plot = SCRIPT_DIR / "stage1_telemetry_overview.png"
plt.savefig(output_plot, dpi=150)
print(f"Plot saved successfully to: {output_plot}")
plt.show()