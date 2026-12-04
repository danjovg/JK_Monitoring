import csv
import glob
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import xlrd
from django.core.management.base import BaseCommand
from django.db.models import Count
from monitoring.models import Client, Device, Plant


def clean_str(val):
    if val is None:
        return ""
    s = str(val).strip()
    if s.lower() in ("nan", "none"):
        return ""
    if s.endswith(".0") and s[:-2].isdigit():
        return s[:-2]
    return s


def parse_date(val):
    s = clean_str(val)
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:10], fmt[:8] if len(s) == 10 else fmt).date()
        except ValueError:
            continue
    return None


def parse_coords(val):
    s = clean_str(val)
    if "," not in s:
        return None, None
    try:
        lat_s, lon_s = [x.strip() for x in s.split(",", 1)]
        return Decimal(lat_s), Decimal(lon_s)
    except Exception:
        return None, None


class Command(BaseCommand):
    help = "Importa Clientes (Empresa), Contactos (Encargado), Plantas y Equipos desde data_import/."

    def handle(self, *args, **options):
        base = Path("data_import")
        csv_matches = sorted(glob.glob(str(base / "*Registro_General*.csv")))
        plant_xls_matches = sorted(glob.glob(str(base / "Plant*.xls")))
        device_xls_matches = sorted(glob.glob(str(base / "Device*.xls")))

        if not csv_matches:
            self.stderr.write("No se encontró *Registro_General*.csv en data_import/")
            return

        growatt_plants = {}
        if plant_xls_matches:
            wb = xlrd.open_workbook(plant_xls_matches[0])
            sh = wb.sheet_by_index(0)
            headers = [clean_str(sh.cell_value(1, c)) for c in range(sh.ncols)]
            for r in range(2, sh.nrows):
                row = dict(zip(headers, [sh.cell_value(r, c) for c in range(sh.ncols)]))
                pname = clean_str(row.get("plantName"))
                if pname:
                    power_w = float(row.get("Total component power(w)") or 0)
                    growatt_plants[pname] = {
                        "kwp": Decimal(str(round(power_w / 1000.0, 2))),
                        "city": clean_str(row.get("city")),
                        "create_date": parse_date(row.get("createDate")),
                    }

        plants_by_name = {}
        created_plants = updated_plants = 0

        with open(csv_matches[0], encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                plant_name = clean_str(row.get("Plant Name"))
                alias = clean_str(row.get("Alias / Cliente"))
                contact_person = clean_str(row.get("Cliente Encargado"))
                code = clean_str(row.get("ID_Planta"))

                # Empresa/Dueño tiene prioridad; si no hay alias, usa el nombre de la persona
                client_name = alias or contact_person or plant_name
                if not client_name and not code:
                    continue

                phone = clean_str(row.get("Teléfono Cliente"))
                client, _ = Client.objects.get_or_create(name=client_name)
                changed = False
                if phone and not client.phone:
                    client.phone = phone
                    changed = True
                if contact_person and contact_person.lower() != client_name.lower() and not client.secondary_contact:
                    client.secondary_contact = contact_person
                    changed = True
                if changed:
                    client.save(update_fields=["phone", "secondary_contact"])

                g_info = growatt_plants.get(plant_name, {})
                csv_kwp = Decimal(clean_str(row.get("Potencia PV (kWp)")) or "0")
                kwp = g_info.get("kwp") if g_info.get("kwp", 0) > 0 else csv_kwp
                lat, lon = parse_coords(row.get("Coords."))
                inst_date = parse_date(row.get("Fecha Instalación")) or g_info.get("create_date")

                lookup_name = plant_name or alias or code
                defaults = {
                    "client": client,
                    "code": code,
                    "quote_number": clean_str(row.get("No. Cotización")),
                    "nis": clean_str(row.get("NIS / CODIN")),
                    "manager": clean_str(row.get("Encargado")),
                    "stage": clean_str(row.get("Etapa")) or "Por Configurar",
                    "bidirectional_status": clean_str(row.get("Contador Bidireccional")),
                    "alias": alias or lookup_name,
                    "installed_kwp": kwp,
                    "installation_date": inst_date,
                    "city": clean_str(row.get("Municipio")) or g_info.get("city") or "Chiquimula",
                    "address": clean_str(row.get("Lugar / Dirección")),
                    "latitude": lat,
                    "longitude": lon,
                }

                plant, created = Plant.objects.update_or_create(name=lookup_name, defaults=defaults)
                if created:
                    created_plants += 1
                else:
                    updated_plants += 1
                if plant_name:
                    plants_by_name[plant_name] = plant

        linked = 0
        if device_xls_matches:
            wb = xlrd.open_workbook(device_xls_matches[0])
            sh = wb.sheet_by_index(0)
            headers = [clean_str(sh.cell_value(1, c)) for c in range(sh.ncols)]
            for r in range(2, sh.nrows):
                row = dict(zip(headers, [sh.cell_value(r, c) for c in range(sh.ncols)]))
                sn = clean_str(row.get("Device SN"))
                pname = clean_str(row.get("Affiliated plant"))
                rated_w = float(row.get("Rated Power") or 0)
                plant = plants_by_name.get(pname) or Plant.objects.filter(name=pname).first()
                if sn and plant:
                    updated = Device.objects.filter(device_sn=sn).update(
                        plant=plant,
                        nominal_kw=Decimal(str(round(rated_w / 1000.0, 2))),
                    )
                    linked += updated

        setansa = plants_by_name.get("SETANSA") or Plant.objects.filter(name="SETANSA").first()
        if setansa:
            linked += Device.objects.filter(device_type="storage", plant__isnull=True).update(plant=setansa)

        # Elimina clientes que quedaron huérfanos (0 proyectos) tras reasignar
        deleted_orphans, _ = Client.objects.annotate(p_count=Count("plants")).filter(p_count=0).delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Listo: {created_plants} creadas, {updated_plants} actualizadas, {linked} equipos vinculados, {deleted_orphans} duplicados eliminados."
            )
        )
