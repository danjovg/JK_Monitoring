import csv
import json
from datetime import timedelta
from decimal import Decimal
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import Client, DailyReading, Device, MaintenanceLog, Plant


def is_supervisor(user):
    return user.is_superuser or user.groups.filter(name="Supervisor").exists()


def supervisor_required(view_func):
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_supervisor(request.user):
            return redirect("operator_panel")
        return view_func(request, *args, **kwargs)
    return _wrapped


@supervisor_required
def sync_now(request):
    if request.method != "POST":
        return redirect("dashboard")

    latest = DailyReading.objects.order_by("-updated_at").first()
    if latest and (timezone.now() - latest.updated_at) < timedelta(minutes=5):
        return redirect("/?sync=wait")

    try:
        call_command("sync_telemetry")
        return redirect("/?sync=ok")
    except Exception:
        return redirect("/?sync=error")


@login_required
def mark_contacted(request, plant_id):
    if request.method == "POST":
        plant = get_object_or_404(Plant, pk=plant_id)
        plant.last_contacted_at = timezone.now()
        plant.last_contacted_by = request.user.username
        plant.save(update_fields=["last_contacted_at", "last_contacted_by"])
    next_url = request.POST.get("next") or "operator_panel"
    return redirect(next_url)


@login_required
def operator_panel(request):
    query = request.GET.get("q", "").strip()
    today = timezone.localdate()

    devices = Device.objects.select_related("plant", "plant__client").all()
    if query:
        devices = devices.filter(
            Q(device_sn__icontains=query)
            | Q(label__icontains=query)
            | Q(plant__name__icontains=query)
            | Q(plant__alias__icontains=query)
        )

    readings_map = {
        r.device_id: r for r in DailyReading.objects.filter(reading_date=today)
    }

    rows = []
    count_on = count_worked = count_fault = count_off = 0

    for d in devices:
        r = readings_map.get(d.device_sn)
        if r and (r.fault_code > 0 or r.warn_code > 0):
            state, state_label = "fault", "Con falla"
            count_fault += 1
        elif r and r.pac_watts > 0:
            state, state_label = "on", "Encendido"
            count_on += 1
        elif r and r.eac_today > 0:
            state, state_label = "worked", "Operó hoy (En espera)"
            count_worked += 1
        else:
            state, state_label = "off", "Sin reporte"
            count_off += 1

        rows.append({
            "device": d,
            "state": state,
            "state_label": state_label,
            "updated_at": r.updated_at if r else None,
        })

    plants_all = Plant.objects.select_related("client").order_by("next_maintenance_date")
    maintenance_followup = [
        p for p in plants_all if p.maintenance_status in ("vencido", "proximo")
    ]

    return render(
        request,
        "operator_panel.html",
        {
            "rows": rows,
            "query": query,
            "is_supervisor": is_supervisor(request.user),
            "count_on": count_on,
            "count_worked": count_worked,
            "count_fault": count_fault,
            "count_off": count_off,
            "maintenance_followup": maintenance_followup,
        },
    )


@supervisor_required
def dashboard(request):
    query = request.GET.get("q", "").strip()
    manager = request.GET.get("manager", "").strip()
    today = timezone.localdate()

    all_devices = Device.objects.select_related("plant", "plant__client").all()
    devices = all_devices
    if query:
        devices = devices.filter(
            Q(device_sn__icontains=query)
            | Q(datalog_sn__icontains=query)
            | Q(label__icontains=query)
            | Q(plant__nis__icontains=query)
            | Q(plant__name__icontains=query)
            | Q(plant__alias__icontains=query)
            | Q(plant__client__name__icontains=query)
        )
    if manager:
        devices = devices.filter(plant__manager=manager)

    readings_map = {
        r.device_id: r for r in DailyReading.objects.filter(reading_date=today)
    }

    rows = []
    total_pac_kw = total_kwh_today = total_gtq_today = total_gtq_all = Decimal("0")
    fault_count = 0

    for d in devices:
        r = readings_map.get(d.device_sn)
        tariff = d.plant.tariff_gtq if d.plant else Decimal("0")
        pac_kw = (r.pac_watts / Decimal("1000")) if r else Decimal("0")
        kwh_today = r.eac_today if r else Decimal("0")
        kwh_total = r.eac_total if r else Decimal("0")
        gtq_today = kwh_today * tariff
        gtq_total = kwh_total * tariff
        has_fault = bool(r and (r.fault_code > 0 or r.warn_code > 0))
        if has_fault:
            fault_count += 1

        total_pac_kw += pac_kw
        total_kwh_today += kwh_today
        total_gtq_today += gtq_today
        total_gtq_all += gtq_total

        rows.append({
            "device": d,
            "reading": r,
            "pac_kw": pac_kw,
            "kwh_today": kwh_today,
            "gtq_today": gtq_today,
            "gtq_total": gtq_total,
            "has_fault": has_fault,
        })

    latest = DailyReading.objects.order_by("-updated_at").first()
    can_sync = True
    wait_seconds = 0
    if latest:
        elapsed = (timezone.now() - latest.updated_at).total_seconds()
        if elapsed < 300:
            can_sync = False
            wait_seconds = int(300 - elapsed)

    managers = list(
        Plant.objects.exclude(manager="").values_list("manager", flat=True).distinct().order_by("manager")
    )

    return render(
        request,
        "dashboard.html",
        {
            "rows": rows,
            "query": query,
            "manager": manager,
            "managers": managers,
            "total_pac_kw": total_pac_kw,
            "total_kwh_today": total_kwh_today,
            "total_gtq_today": total_gtq_today,
            "total_gtq_all": total_gtq_all,
            "fault_count": fault_count,
            "last_sync": latest.updated_at if latest else None,
            "can_sync": can_sync,
            "wait_minutes": (wait_seconds // 60) + 1 if wait_seconds else 0,
            "sync_status": request.GET.get("sync", ""),
        },
    )


@supervisor_required
def alerts_center(request):
    today = timezone.localdate()
    now_local = timezone.localtime()

    fault_readings = DailyReading.objects.filter(
        reading_date=today
    ).filter(Q(fault_code__gt=0) | Q(warn_code__gt=0)).select_related("device", "device__plant", "device__plant__client")

    readings_today_map = {
        r.device_id: r for r in DailyReading.objects.filter(reading_date=today)
    }
    offline_devices = []
    for d in Device.objects.select_related("plant", "plant__client").all():
        r = readings_today_map.get(d.device_sn)
        if not r or (now_local.hour >= 10 and r.eac_today <= 0):
            offline_devices.append({"device": d, "reading": r})

    # Caída histórica: promedio últimos 7 días vs 30 días previos (>20% abajo)
    low_prod_plants = []
    last_7_start = today - timedelta(days=6)
    prev_30_start = today - timedelta(days=36)
    prev_30_end = today - timedelta(days=7)

    plants = Plant.objects.select_related("client").prefetch_related("devices").order_by("next_maintenance_date")
    for p in plants:
        sns = [d.device_sn for d in p.devices.all()]
        if not sns:
            continue
        avg_7 = (
            DailyReading.objects.filter(device_id__in=sns, reading_date__gte=last_7_start)
            .values("reading_date")
            .annotate(day_kwh=Sum("eac_today"))
            .aggregate(avg=Avg("day_kwh"))["avg"]
        )
        avg_30 = (
            DailyReading.objects.filter(device_id__in=sns, reading_date__range=(prev_30_start, prev_30_end))
            .values("reading_date")
            .annotate(day_kwh=Sum("eac_today"))
            .aggregate(avg=Avg("day_kwh"))["avg"]
        )
        if avg_7 is not None and avg_30 and avg_30 > 0 and avg_7 < (avg_30 * Decimal("0.80")):
            drop_pct = ((avg_30 - avg_7) / avg_30) * Decimal("100")
            low_prod_plants.append({
                "plant": p,
                "avg_7": avg_7,
                "avg_30": avg_30,
                "drop_pct": drop_pct,
            })

    due_plants = [p for p in plants if p.maintenance_status in ("vencido", "proximo")]

    return render(
        request,
        "alerts.html",
        {
            "fault_readings": fault_readings,
            "offline_devices": offline_devices,
            "low_prod_plants": low_prod_plants,
            "due_plants": due_plants,
        },
    )


@supervisor_required
def plant_detail(request, plant_id):
    plant = get_object_or_404(Plant.objects.select_related("client"), pk=plant_id)
    today = timezone.localdate()
    devices = list(plant.devices.all())
    device_sns = [d.device_sn for d in devices]

    readings_today = {
        r.device_id: r
        for r in DailyReading.objects.filter(device_id__in=device_sns, reading_date=today)
    }

    kwh_values = [readings_today[sn].eac_today for sn in device_sns if sn in readings_today]
    avg_kwh_today = (sum(kwh_values) / len(kwh_values)) if kwh_values else Decimal("0")

    inverter_rows = []
    plant_pac_kw = plant_kwh_today = plant_kwh_total = Decimal("0")

    for d in devices:
        r = readings_today.get(d.device_sn)
        pac_kw = (r.pac_watts / Decimal("1000")) if r else Decimal("0")
        kwh_today = r.eac_today if r else Decimal("0")
        kwh_total = r.eac_total if r else Decimal("0")
        gtq_today = kwh_today * plant.tariff_gtq
        gtq_total = kwh_total * plant.tariff_gtq
        low_prod = bool(avg_kwh_today >= Decimal("2") and kwh_today < (avg_kwh_today * Decimal("0.80")))
        has_fault = bool(r and (r.fault_code > 0 or r.warn_code > 0))

        plant_pac_kw += pac_kw
        plant_kwh_today += kwh_today
        plant_kwh_total += kwh_total

        inverter_rows.append({
            "device": d,
            "reading": r,
            "pac_kw": pac_kw,
            "kwh_today": kwh_today,
            "kwh_total": kwh_total,
            "gtq_today": gtq_today,
            "gtq_total": gtq_total,
            "temp_c": r.temp_c if r else Decimal("0"),
            "low_prod": low_prod,
            "has_fault": has_fault,
        })

    since = today - timedelta(days=29)
    daily_agg = (
        DailyReading.objects.filter(device_id__in=device_sns, reading_date__gte=since)
        .values("reading_date")
        .annotate(total_kwh=Sum("eac_today"))
        .order_by("reading_date")
    )
    chart_dates = [row["reading_date"].strftime("%d/%m") for row in daily_agg]
    chart_kwh = [float(row["total_kwh"] or 0) for row in daily_agg]
    chart_gtq = [round(float((row["total_kwh"] or 0) * plant.tariff_gtq), 2) for row in daily_agg]

    inv_labels = [row["device"].label or row["device"].device_sn[-6:] for row in inverter_rows]
    inv_kwh = [float(row["kwh_today"]) for row in inverter_rows]

    specific_yield = (
        (plant_kwh_today / plant.installed_kwp)
        if plant.installed_kwp and plant.installed_kwp > 0
        else Decimal("0")
    )
    plant_gtq_total = plant_kwh_total * plant.tariff_gtq
    roi_percent = (
        (plant_gtq_total / plant.investment_gtq) * Decimal("100")
        if plant.investment_gtq and plant.investment_gtq > 0
        else None
    )

    return render(
        request,
        "plant_detail.html",
        {
            "plant": plant,
            "inverter_rows": inverter_rows,
            "plant_pac_kw": plant_pac_kw,
            "plant_kwh_today": plant_kwh_today,
            "plant_gtq_today": plant_kwh_today * plant.tariff_gtq,
            "plant_gtq_total": plant_gtq_total,
            "specific_yield": specific_yield,
            "roi_percent": roi_percent,
            "maintenances": plant.maintenances.all()[:10],
            "chart_dates_json": json.dumps(chart_dates),
            "chart_kwh_json": json.dumps(chart_kwh),
            "chart_gtq_json": json.dumps(chart_gtq),
            "inv_labels_json": json.dumps(inv_labels),
            "inv_kwh_json": json.dumps(inv_kwh),
        },
    )


@supervisor_required
def plant_export_csv(request, plant_id):
    plant = get_object_or_404(Plant, pk=plant_id)
    device_sns = list(plant.devices.values_list("device_sn", flat=True))
    daily_agg = (
        DailyReading.objects.filter(device_id__in=device_sns)
        .values("reading_date")
        .annotate(total_kwh=Sum("eac_today"))
        .order_by("-reading_date")
    )

    filename = f"historial_{plant.nis or plant.name}.csv"
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")

    writer = csv.writer(response)
    writer.writerow(["Fecha", "NIS", "Planta", "Energia (kWh)", "Tarifa (Q/kWh)", "Ahorro (GTQ)"])
    for row in daily_agg:
        kwh = row["total_kwh"] or Decimal("0")
        gtq = kwh * plant.tariff_gtq
        writer.writerow([
            row["reading_date"].strftime("%Y-%m-%d"),
            plant.nis,
            plant.alias or plant.name,
            f"{kwh:.2f}",
            f"{plant.tariff_gtq:.4f}",
            f"{gtq:.2f}",
        ])
    return response


@supervisor_required
def plant_report_pdf(request, plant_id):
    plant = get_object_or_404(Plant.objects.select_related("client"), pk=plant_id)
    today = timezone.localdate()
    device_sns = list(plant.devices.values_list("device_sn", flat=True))
    since = today - timedelta(days=29)

    readings_today = DailyReading.objects.filter(device_id__in=device_sns, reading_date=today)
    total_kwh_all = sum((r.eac_total for r in readings_today), Decimal("0"))
    total_gtq_all = total_kwh_all * plant.tariff_gtq
    co2_kg = total_kwh_all * Decimal("0.997")

    daily_agg = (
        DailyReading.objects.filter(device_id__in=device_sns, reading_date__gte=since)
        .values("reading_date")
        .annotate(total_kwh=Sum("eac_today"))
        .order_by("-reading_date")
    )
    daily_rows = []
    month_kwh = Decimal("0")
    for row in daily_agg:
        kwh = row["total_kwh"] or Decimal("0")
        month_kwh += kwh
        daily_rows.append({
            "date": row["reading_date"],
            "kwh": kwh,
            "gtq": kwh * plant.tariff_gtq,
        })

    month_gtq = month_kwh * plant.tariff_gtq
    roi_percent = (
        (total_gtq_all / plant.investment_gtq) * Decimal("100")
        if plant.investment_gtq and plant.investment_gtq > 0
        else None
    )

    return render(
        request,
        "plant_report.html",
        {
            "plant": plant,
            "today": today,
            "month_kwh": month_kwh,
            "month_gtq": month_gtq,
            "total_kwh_all": total_kwh_all,
            "total_gtq_all": total_gtq_all,
            "co2_kg": co2_kg,
            "roi_percent": roi_percent,
            "daily_rows": daily_rows,
        },
    )


@supervisor_required
def clients_list(request):
    manager = request.GET.get("manager", "").strip()
    stage = request.GET.get("stage", "").strip()

    clients = Client.objects.all()
    if manager:
        clients = clients.filter(plants__manager=manager)
    if stage:
        clients = clients.filter(plants__stage=stage)

    clients = clients.annotate(
        plant_count=Count("plants", distinct=True),
        total_kwp=Sum("plants__installed_kwp"),
    ).prefetch_related("plants").distinct()

    managers = list(
        Plant.objects.exclude(manager="").values_list("manager", flat=True).distinct().order_by("manager")
    )
    stages = list(
        Plant.objects.exclude(stage="").values_list("stage", flat=True).distinct().order_by("stage")
    )

    return render(
        request,
        "clients.html",
        {
            "clients": clients,
            "manager": manager,
            "stage": stage,
            "managers": managers,
            "stages": stages,
        },
    )


@supervisor_required
def maintenance_list(request):
    if request.method == "POST":
        plant = get_object_or_404(Plant, pk=request.POST.get("plant_id"))
        MaintenanceLog.objects.create(
            plant=plant,
            service_date=request.POST.get("service_date") or timezone.localdate(),
            service_type=request.POST.get("service_type", "preventive"),
            technician=request.POST.get("technician", "").strip(),
            notes=request.POST.get("notes", "").strip(),
        )
        return redirect("maintenances")

    plants = Plant.objects.select_related("client").order_by("next_maintenance_date")
    logs = MaintenanceLog.objects.select_related("plant", "plant__client")[:20]
    return render(
        request,
        "maintenances.html",
        {"plants": plants, "logs": logs, "today": timezone.localdate()},
    )
