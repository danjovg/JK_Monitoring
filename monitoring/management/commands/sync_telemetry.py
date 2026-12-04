import os
from collections import defaultdict
from decimal import Decimal
import requests
from django.core.management.base import BaseCommand
from django.utils import timezone
from monitoring.models import DailyReading, Device


class Command(BaseCommand):
    help = "Sincroniza la telemetría actual (queryLastData) de todos los equipos en PostgreSQL."

    def handle(self, *args, **options):
        token = os.getenv("GROWATT_API_TOKEN")
        base_url = os.getenv("GROWATT_BASE_URL", "https://openapi.growatt.com/v4/new-api")
        today = timezone.localdate()

        by_type = defaultdict(list)
        for d in Device.objects.all():
            by_type[d.device_type].append(d.device_sn)

        total_saved = 0
        for dev_type, sns in by_type.items():
            resp = requests.post(
                f"{base_url}/queryLastData",
                headers={"token": token},
                data={"deviceSn": ",".join(sns), "deviceType": dev_type},
                timeout=20,
            )
            resp.raise_for_status()
            payload = resp.json()
            if payload.get("code") != 0:
                self.stderr.write(f"Error en tipo '{dev_type}': {payload}")
                continue

            records = payload.get("data", {}).get(dev_type, []) or []
            for item in records:
                sn = item.get("serialNum") or item.get("deviceSn")
                if not sn:
                    continue
                pac = Decimal(str(item.get("pac") or item.get("ppv") or 0))
                eac_today = Decimal(str(item.get("eacToday") or item.get("eToday") or 0))
                eac_total = Decimal(str(item.get("eacTotal") or item.get("eTotal") or 0))
                temp_c = Decimal(str(item.get("temp1") or 0))
                fault_code = int(item.get("faultType") or 0)
                warn_code = int(item.get("warnCode") or 0)
                status = int(item.get("status") or 0)

                DailyReading.objects.update_or_create(
                    device_id=sn,
                    reading_date=today,
                    defaults={
                        "pac_watts": pac,
                        "eac_today": eac_today,
                        "eac_total": eac_total,
                        "temp_c": temp_c,
                        "fault_code": fault_code,
                        "warn_code": warn_code,
                        "status": status,
                    },
                )
                total_saved += 1

        self.stdout.write(self.style.SUCCESS(f"Telemetría actualizada para {total_saved} equipos ({today})."))
