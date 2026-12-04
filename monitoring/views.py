import json
from datetime import timedelta
from decimal import Decimal
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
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
    count_on = 0
    count_worked = 0
    count_fault = 0
    count_off = 0

    for d in devices:
        r = readings_map.get(d.device_sn)
        if r and (r.fault_code > 0 or r.warn_code > 0):
            state = "fault"
            state_label = "Con falla"
            count_fault += 1
        elif r and r.pac_watts > 0:
            state = "on"
            state_label = "Encendido"
            count_on += 1
        elif r and r.eac_today > 0:
            state = "worked"
            state_label = "Operó hoy (En espera)"
            count_worked += 1
        else:
            state = "off"
            state_label = "Sin reporte"
            count_off += 1

        rows.append({
            "device": d,
            "state": state,
            "state_label": state_label,
            "updated_at": r.updated_at if r else None,
        })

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
        },
    )


@supervisor_required
def dashboard(request):
    query = request.GET.get("q", "").strip()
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

    readings_map = {
        r.device_id: r for r in DailyReading.objects.filter(reading_date=today)
    }

    rows = []
    total_pac_kw = Decimal("0")
    total_kwh_today = Decimal("0")
    total_gtq_today = Decimal("0")
    total_gtq_all = Decimal("0")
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

    plants = Plant.objects.select_related("client").all()
    alerts_due = [p for p in plants if p.maintenance_status in ("vencido", "proximo")]

    context = {
        "rows": rows,
        "query": query,
        "total_pac_kw": total_pac_kw,
        "total_kwh_today": total_kwh_today,
        "total_gtq_today": total_gtq_today,
        "total_gtq_all": total_gtq_all,
        "alerts_count": len(alerts_due),
        "fault_count": fault_count,
    }
    return render(request, "dashboard.html", context)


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
    plant_pac_kw = Decimal("0")
    plant_kwh_today = Decimal("0")
    plant_kwh_total = Decimal("0")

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

    context = {
        "plant": plant,
        "inverter_rows": inverter_rows,
        "plant_pac_kw": plant_pac_kw,
        "plant_kwh_today": plant_kwh_today,
        "plant_gtq_today": plant_kwh_today * plant.tariff_gtq,
        "plant_gtq_total": plant_kwh_total * plant.tariff_gtq,
        "specific_yield": specific_yield,
        "maintenances": plant.maintenances.all()[:10],
        "chart_dates_json": json.dumps(chart_dates),
        "chart_kwh_json": json.dumps(chart_kwh),
        "chart_gtq_json": json.dumps(chart_gtq),
        "inv_labels_json": json.dumps(inv_labels),
        "inv_kwh_json": json.dumps(inv_kwh),
    }
    return render(request, "plant_detail.html", context)


@supervisor_required
def clients_list(request):
    clients = Client.objects.annotate(
        plant_count=Count("plants", distinct=True),
        device_count=Count("plants__devices", distinct=True),
        total_kwp=Sum("plants__installed_kwp"),
    ).prefetch_related("plants")
    return render(request, "clients.html", {"clients": clients})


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
