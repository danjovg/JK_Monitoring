from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import render
from .models import Device


@login_required
def dashboard(request):
    query = request.GET.get("q", "").strip()
    all_devices = Device.objects.all()
    devices = all_devices
    if query:
        devices = devices.filter(
            Q(device_sn__icontains=query)
            | Q(datalog_sn__icontains=query)
            | Q(client_name__icontains=query)
            | Q(house_name__icontains=query)
            | Q(location__icontains=query)
        )

    context = {
        "devices": devices,
        "query": query,
        "total_count": all_devices.count(),
        "count_min": all_devices.filter(device_type="min").count(),
        "count_storage": all_devices.filter(device_type="storage").count(),
    }
    return render(request, "dashboard.html", context)
