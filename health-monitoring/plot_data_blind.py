import pandas as pd
import matplotlib.pyplot as plt
import argparse
import os

def plot_telemetry(input_file, output_file):
    # Load dataset
    df = pd.read_csv(input_file)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    
    # Create subplots for 6 telemetry channels
    fig, axes = plt.subplots(6, 1, figsize=(14, 16), sharex=True)
    fig.suptitle(f"Telemetry Time-Series Analysis ({os.path.basename(input_file)})", fontsize=16, fontweight='bold')

    # Identify Eclipse regions where solar current is ~0
    is_eclipse = df['solar_current_a'] < 0.05

    channels = [
        ('batt_v', 'Battery Voltage (V)', 'blue', (7.0, 8.5)),
        ('solar_current_a', 'Solar Current (A)', 'orange', (-0.1, 1.2)),
        ('bus_current_a', 'Bus Current (A)', 'red', (0.2, 1.8)),
        ('temp_panel_c', 'Panel Temp (°C)', 'green', (-30, 60)),
        ('temp_battery_c', 'Battery Temp (°C)', 'purple', (0, 25)),
        ('uptime_s', 'Uptime (s)', 'brown', None)
    ]

    for ax, (col, label, color, ylim) in zip(axes, channels):
        if col in df.columns:
            ax.plot(df['timestamp'], df[col], label=label, color=color, linewidth=1.2)
            ax.set_ylabel(label, fontsize=10, fontweight='bold')
            ax.grid(True, linestyle='--', alpha=0.6)
            
            if ylim:
                ax.set_ylim(ylim)

            # Shade Eclipse regions (solar current ~ 0) in light grey
            ax.fill_between(df['timestamp'], ax.get_ylim()[0], ax.get_ylim()[1], 
                            where=is_eclipse, color='gray', alpha=0.2, label='Eclipse (Derived)')

    axes[-1].set_xlabel("Timestamp (UTC)", fontsize=11, fontweight='bold')
    plt.xticks(rotation=30)
    plt.tight_layout(rect=[0, 0, 1, 0.97])

    # Save output plot
    plt.savefig(output_file, dpi=300)
    print(f"✅ Successfully generated telemetry plot: {output_file}")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Plot blind telemetry dataset without requiring eclipse_predicted column.")
    parser.add_argument('--input', default='health-monitoring/anomalous_blind.csv', help='Input CSV file path')
    parser.add_argument('--output', default='health-monitoring/plot_anomalous_blind.png', help='Output PNG file path')
    
    args = parser.parse_args()
    plot_telemetry(args.input, args.output)