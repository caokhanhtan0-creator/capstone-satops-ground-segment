import pandas as pd

df = pd.read_csv("health-monitoring/normal.csv")

print("=== SEED 25 MEASURED TELEMETRY RANGES ===")
print(f"batt_v:          {df['batt_v'].min():.2f} V to {df['batt_v'].max():.2f} V")
print(f"solar_current_a: {df['solar_current_a'].min():.2f} A to {df['solar_current_a'].max():.2f} A")
print(f"temp_panel_c:    {df['temp_panel_c'].min():.2f} °C to {df['temp_panel_c'].max():.2f} °C")
print(f"temp_battery_c:  {df['temp_battery_c'].min():.2f} °C to {df['temp_battery_c'].max():.2f} °C")
print(f"bus_current_a:   {df['bus_current_a'].min():.3f} A to {df['bus_current_a'].max():.3f} A")
print(f"uptime_s:        {df['uptime_s'].min()} s to {df['uptime_s'].max()} s")