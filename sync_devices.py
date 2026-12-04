import os
import psycopg
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("GROWATT_API_TOKEN")
BASE_URL = os.getenv("GROWATT_BASE_URL", "https://openapi.growatt.com/v4/new-api")
DB_URL = os.getenv("DATABASE_URL")


def fetch_devices():
    devices = []
    page = 1
    while True:
        resp = requests.post(
            f"{BASE_URL}/queryDeviceList",
            headers={"token": TOKEN},
            data={"page": page, "perpage": 100},
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            raise RuntimeError(f"Error API Growatt: {payload}")

        page_data = payload["data"]
        devices.extend(page_data.get("data", []))
        if page_data.get("lastPager", True):
            break
        page += 1
    return devices


def save_devices(devices):
    sql = """
        INSERT INTO devices (device_sn, datalog_sn, device_type, api_create_date, synced_at)
        VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
        ON CONFLICT (device_sn) DO UPDATE SET
            datalog_sn = EXCLUDED.datalog_sn,
            device_type = EXCLUDED.device_type,
            api_create_date = EXCLUDED.api_create_date,
            synced_at = CURRENT_TIMESTAMP;
    """
    with psycopg.connect(DB_URL) as conn:
        with conn.cursor() as cur:
            for d in devices:
                cur.execute(
                    sql,
                    (
                        d["deviceSn"],
                        d["datalogSn"],
                        d["deviceType"],
                        d.get("createDate"),
                    ),
                )
            cur.execute("SELECT device_type, COUNT(*) FROM devices GROUP BY device_type;")
            summary = cur.fetchall()
        conn.commit()
    return summary


if __name__ == "__main__":
    items = fetch_devices()
    summary = save_devices(items)
    print(f"Sincronizados {len(items)} equipos en PostgreSQL:", summary)
