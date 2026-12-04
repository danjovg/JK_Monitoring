from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import Client, Device, MaintenanceLog, Plant


@login_required
def dashboard(request):
    query = request.GET.get("q", "").strip()
    all_devices = Device.objects.select_related("plant", "plant__client").all()
    devices = all_devices
    if query:
        devices = devices.filter(
            Q(device_sn__icontains=query)
            | Q(datalog_sn__icontains=query)
            | Q(plant__name__icontains=query)
            | Q(plant__alias__icontains=query)
            | Q(plant__client__name__icontains=query)
        )

    plants = Plant.objects.select_related("client").all()
    alerts_due = [p for p in plants if p.maintenance_status in ("vencido", "proximo")]

    context = {
        "devices": devices,
        "query": query,
        "total_clients": Client.objects.count(),
        "total_plants": plants.count(),
        "total_devices": all_devices.count(),
        "total_kwp": plants.aggregate(total=Sum("installed_kwp"))["total"] or 0,
        "alerts_count": len(alerts_due),
    }
    return render(request, "dashboard.html", context)


@login_required
def clients_list(request):
    clients = Client.objects.annotate(
        plant_count=Count("plants", distinct=True),
        device_count=Count("plants__devices", distinct=True),
        total_kwp=Sum("plants__installed_kwp"),
    ).prefetch_related("plants")
    return render(request, "clients.html", {"clients": clients})


@login_required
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
