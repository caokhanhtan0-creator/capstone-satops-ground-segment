import sys
import os
import pandas as pd
import matplotlib.pyplot as plt

def plot_telemetry(csv_path, output_png):
    if not os.path.exists(csv_path):
        print(f"Error: File '{csv_path}' not found.")
        return

    df = pd.read_csv(csv_path)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    
    fig, axes = plt.subplots(6, 1, figsize=(14, 12), sharex=True)
    
    channels = [
        ('batt_v', 'Batt Volts (V)', 'blue'),
        ('solar_current_a', 'Solar Curr (A)', 'orange'),
        ('temp_panel_c', 'Panel Temp (°C)', 'red'),
        ('temp_battery_c', 'Batt Temp (°C)', 'magenta'),
        ('bus_current_a', 'Bus Curr (A)', 'purple'),
        ('uptime_s', 'Uptime (s)', 'green')
    ]
    
    # Identify predicted eclipse intervals for shading
    eclipse_starts = df[(df['eclipse_predicted'] == 1) & (df['eclipse_predicted'].shift(1, fill_value=0) == 0)]['timestamp']
    eclipse_ends = df[(df['eclipse_predicted'] == 0) & (df['eclipse_predicted'].shift(1, fill_value=0) == 1)]['timestamp']
    
    for ax, (col, label, color) in zip(axes, channels):
        ax.plot(df['timestamp'], df[col], label=col, color=color, linewidth=1)
        ax.set_ylabel(label)
        ax.grid(True, linestyle='--', alpha=0.6)
        
        # Shade eclipse zones
        for start, end in zip(eclipse_starts, eclipse_ends):
            ax.axvspan(start, end, color='gray', alpha=0.25)
            
    axes[-1].set_xlabel("Time")
    plt.suptitle(f"Telemetry Analysis: {csv_path}", fontsize=14)
    plt.tight_layout()
    plt.savefig(output_png, dpi=300)
    plt.close(fig)
    print(f"Plot saved to {output_png}")

if __name__ == "__main__":
    if len(sys.argv) == 3:
        plot_telemetry(sys.argv[1], sys.argv[2])
    else:
        print("Generating telemetry analysis plots for both normal and anomalous datasets...")
        plot_telemetry("health-monitoring/normal.csv", "health-monitoring/plot_normal.png")
        plot_telemetry("health-monitoring/anomalous.csv", "health-monitoring/plot_anomalous.png")