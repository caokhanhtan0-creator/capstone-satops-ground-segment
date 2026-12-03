import json
from pathlib import Path
raw = json.loads(Path("capstone/scope_numbers/raw_output.txt").read_text())
c_min = raw["phase_contact_min_range"]["min_total_contact_min_24h"]
c_max = raw["phase_contact_min_range"]["max_total_contact_min_24h"]
net_min_mb = (38400.0 * c_min * 60.0 / 8.0 / 1e6) * 0.80
net_max_mb = (38400.0 * c_max * 60.0 / 8.0 / 1e6) * 0.80
gen_mb = 48.50
print(f"contact_min_range={c_min}..{c_max} net_mb={net_min_mb:.2f}..{net_max_mb:.2f} gen_mb={gen_mb:.2f} deficit_min={gen_mb-net_max_mb:.2f}")
