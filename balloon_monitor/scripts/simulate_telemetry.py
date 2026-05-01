import json
import random
import time
import urllib.request
from datetime import datetime, timezone


TASK_ID = 1
DEVICE_ID = 1
URL = "http://127.0.0.1:8000/api/telemetry/ingest"


def post_payload(payload: dict) -> None:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        print(response.status, response.read().decode("utf-8"))


def main() -> None:
    longitude = 121.52
    latitude = 31.28
    altitude = 3200
    battery = 70

    while True:
        longitude += random.uniform(0.001, 0.006)
        latitude += random.uniform(0.001, 0.004)
        altitude += random.uniform(120, 220)
        battery -= random.uniform(0.1, 0.5)
        payload = {
            "task_id": TASK_ID,
            "device_id": DEVICE_ID,
            "reported_at": datetime.now(timezone.utc).isoformat(),
            "longitude": round(longitude, 6),
            "latitude": round(latitude, 6),
            "altitude": round(altitude, 2),
            "speed": round(random.uniform(12, 24), 2),
            "direction": round(random.uniform(60, 120), 2),
            "temperature": round(random.uniform(-25, 8), 2),
            "humidity": round(random.uniform(20, 80), 2),
            "pressure": round(random.uniform(680, 980), 2),
            "battery_level": round(max(battery, 5), 2),
            "signal_strength": round(random.uniform(50, 90), 2),
            "raw_payload": "simulated-payload",
        }
        post_payload(payload)
        time.sleep(3)


if __name__ == "__main__":
    main()

