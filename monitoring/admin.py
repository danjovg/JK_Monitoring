from django.contrib import admin
from .models import Device


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_sn", "client_name", "house_name", "location", "device_type")
    list_editable = ("client_name", "house_name", "location")
    list_filter = ("device_type",)
    search_fields = ("device_sn", "datalog_sn", "client_name", "house_name", "location")
