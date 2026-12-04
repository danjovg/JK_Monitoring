from django.contrib import admin
from .models import Client, Device, MaintenanceLog, Plant


class PlantInline(admin.TabularInline):
    model = Plant
    extra = 0
    fields = ("nis", "name", "alias", "installed_kwp", "tariff_gtq", "city", "next_maintenance_date")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "email", "total_plants")
    search_fields = ("name", "phone", "email")
    inlines = [PlantInline]

    @admin.display(description="Proyectos")
    def total_plants(self, obj):
        return obj.plants.count()


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    list_display = (
        "nis",
        "alias_or_name",
        "client",
        "plant_type",
        "installed_kwp",
        "tariff_gtq",
        "city",
        "last_maintenance_date",
        "next_maintenance_date",
    )
    list_filter = ("plant_type", "city", "client")
    search_fields = ("nis", "name", "alias", "client__name", "address")

    @admin.display(description="Planta")
    def alias_or_name(self, obj):
        return obj.alias or obj.name


@admin.register(MaintenanceLog)
class MaintenanceLogAdmin(admin.ModelAdmin):
    list_display = ("plant", "service_date", "service_type", "technician")
    list_filter = ("service_type", "service_date")
    search_fields = ("plant__name", "plant__alias", "plant__client__name", "technician")


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_sn", "datalog_sn", "label", "device_type", "plant", "synced_at")
    list_editable = ("label", "plant")
    list_filter = ("device_type", "plant__client")
    search_fields = ("device_sn", "datalog_sn", "plant__name", "plant__alias", "plant__client__name")


from .models import DailyReading

@admin.register(DailyReading)
class DailyReadingAdmin(admin.ModelAdmin):
    list_display = ("device", "reading_date", "pac_watts", "eac_today", "eac_total", "status", "updated_at")
    list_filter = ("reading_date", "status")
    search_fields = ("device__device_sn", "device__plant__name", "device__plant__alias")
