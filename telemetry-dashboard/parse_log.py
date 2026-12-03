import csv
import re
import os

# Determine root path of parse_log.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_LOG = os.path.join(BASE_DIR, "..", "beacon-decode", "hexdump_baseline.txt")
OUTPUT_CSV = os.path.join(BASE_DIR, "telemetry.csv")

def parse_hexdump():
    if os.path.exists(INPUT_LOG):
        log_path = INPUT_LOG
    else:
        # Fallback to local directory
        alt_path = os.path.join(BASE_DIR, "hexdump_baseline.txt")
        if os.path.exists(alt_path):
            log_path = alt_path
        else:
            raise FileNotFoundError(f"Cannot find log file at {INPUT_LOG} or {alt_path}")

    print(f"Reading log file: {log_path}")
    
    with open(log_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Search for an actual ISO timestamp in the log header/content
    timestamp_match = re.search(r"(\d{4}-\d{2}-\d{2}[\sT]\d{2}:\d{2}:\d{2})", content)
    
    # FIX ISSUE #3:
    # If no timestamp exists in the raw hexdump log, assign 'unknown' or explicit observation time.
    frame_timestamp = timestamp_match.group(1) if timestamp_match else "unknown"

    blocks = content.split("pdu vector contents =")
    parsed_frames = []
    seen_payloads = set()

    for block in blocks:
        hex_bytes = []
        lines = block.strip().split("\n")
        
        for line in lines:
            if ":" in line:
                parts = line.split(":", 1)
                tokens = parts[1].strip().split()
                for t in tokens:
                    if len(t) == 2 and re.match(r"^[0-9a-fA-F]{2}$", t):
                        hex_bytes.append(t)
        
        if len(hex_bytes) < 30:
            continue

        raw_hex_str = "".join(hex_bytes).lower()
        if raw_hex_str in seen_payloads:
            continue
        seen_payloads.add(raw_hex_str)

        try:
            data = bytearray([int(b, 16) for b in hex_bytes])
            
            if len(data) >= 0x0080:
                # -------------------------------------------------------------
                # UNVERIFIED LAYOUT ASSUMPTIONS (Refer to README / limits.json)
                # -------------------------------------------------------------
                # 0x20-0x21: Reset counter (2 bytes, Little-Endian)
                reset_count = data[0x0020] | (data[0x0021] << 8)
                
                # 0x2B: Battery Voltage (1 byte, 20mV scale) - [UNVERIFIED]
                raw_vbat = data[0x002B]
                vbat_v = round((raw_vbat * 20) / 1000.0, 3)
                
                # 0x30-0x33: System Uptime in seconds (4 bytes, Little-Endian)
                uptime_s = data[0x0030] | (data[0x0031] << 8) | (data[0x0032] << 16) | (data[0x0033] << 24)
                
                # 0x3A: OBC Temperature (1 byte, signed int8) - [UNVERIFIED: 0x00 = 0.0C]
                temp_raw = data[0x003A]
                obc_temp_c = float(temp_raw if temp_raw < 128 else temp_raw - 256)

                # 0x77-0x87: Spacecraft Callsign ASCII
                callsign_bytes = data[0x0077:0x0088]
                callsign = callsign_bytes.decode("ascii", errors="ignore").strip("\x00").strip()

                frame_data = {
                    "timestamp": frame_timestamp,
                    "callsign": callsign if callsign else "ROBUSTA-1U FX6FRB",
                    "vbat_v": vbat_v,
                    "obc_temp_c": obc_temp_c,
                    "uptime_s": uptime_s,
                    "reset_count": reset_count
                }
                parsed_frames.append(frame_data)
            
        except Exception as e:
            print(f"Error parsing frame block: {e}")

    fieldnames = ["timestamp", "callsign", "vbat_v", "obc_temp_c", "uptime_s", "reset_count"]
    
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(parsed_frames)
        
    print(f"Successfully parsed {len(parsed_frames)} frame(s) into {OUTPUT_CSV}")

if __name__ == "__main__":
    parse_hexdump()