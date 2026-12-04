from django.contrib import admin
from .models import Client, DailyReading, Device, MaintenanceLog, Plant


class PlantInline(admin.TabularInline):
    model = Plant
    extra = 0
    fields = ("nis", "name", "alias", "panel_count", "panel_wattage", "installed_kwp", "tariff_gtq", "next_maintenance_date")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "secondary_contact", "secondary_phone", "total_plants")
    search_fields = ("name", "phone", "secondary_contact", "email")
    inlines = [PlantInline]

    @admin.display(description="Proyectos")
    def total_plants(self, obj):
        return obj.plants.count()


@admin.register(Plant)
class PlantAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "nis",
        "alias_or_name",
        "client",
        "manager",
        "stage",
        "panel_count",
        "panel_wattage",
        "installed_kwp",
        "tariff_gtq",
        "next_maintenance_date",
    )
    list_editable = ("panel_count", "panel_wattage")
    list_filter = ("stage", "manager", "bidirectional_status", "utility_provider", "city")
    search_fields = ("code", "quote_number", "nis", "name", "alias", "client__name", "manager", "address")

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
    list_display = ("device_sn", "datalog_sn", "label", "nominal_kw", "device_type", "plant")
    list_editable = ("label", "nominal_kw", "plant")
    list_filter = ("device_type", "plant__client")
    search_fields = ("device_sn", "datalog_sn", "label", "plant__name", "plant__alias")


@admin.register(DailyReading)
class DailyReadingAdmin(admin.ModelAdmin):
    list_display = ("device", "reading_date", "pac_watts", "eac_today", "eac_total", "temp_c", "fault_code", "updated_at")
    list_filter = ("reading_date", "fault_code")
    search_fields = ("device__device_sn", "device__plant__name", "device__plant__alias")
