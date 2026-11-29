
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path

log_dir = (
    Path(__file__).resolve().parent.parent
    / "logs"
)

files = list(log_dir.glob("driving_*.csv"))

if not files:
    raise SystemExit("No driving logs found.")

latest_file = max(
    files,
    key=lambda file: file.stat().st_mtime
)

df = pd.read_csv(latest_file)

if df.empty:
    raise SystemExit("Driving log is empty.")

df["timestamp"] = pd.to_datetime(df["timestamp"])

df["elapsed_seconds"] = (
    df["timestamp"] - df["timestamp"].iloc[0]
).dt.total_seconds()

print("\nKartVision AI - Driving Analytics")
print("--------------------------------")
print(f"Session: {latest_file.name}")
print(f"Total records: {len(df)}")

print(
    f"Duration: "
    f"{df['elapsed_seconds'].max():.2f} seconds"
)

print(
    f"Average absolute throttle: "
    f"{df['throttle_pct'].abs().mean():.2f}%"
)

print(
    f"Emergency stop samples: "
    f"{df['emergency_stop'].sum()}"
)

plt.figure(figsize=(12, 6))

plt.plot(
    df["elapsed_seconds"],
    df["steering_pct"],
    label="Steering"
)

plt.plot(
    df["elapsed_seconds"],
    df["throttle_pct"],
    label="Throttle"
)

plt.axhline(0, linestyle="--")

plt.title("KartVision AI - Driving Telemetry")
plt.xlabel("Elapsed Time (seconds)")
plt.ylabel("Command Percentage")
plt.ylim(-110, 110)
plt.legend()
plt.grid(alpha=0.3)
plt.tight_layout()
plt.show()
