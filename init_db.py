import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv

load_dotenv()

sql = Path("schema.sql").read_text(encoding="utf-8")
with psycopg.connect(os.getenv("DATABASE_URL")) as conn:
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()

print("Esquema aplicado correctamente en growatt_dev.")
