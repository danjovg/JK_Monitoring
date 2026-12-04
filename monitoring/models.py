import re
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote
from django.db import models
from django.utils import timezone


class Client(models.Model):
    name = models.CharField("Nombre / Empresa", max_length=150)
    phone = models.CharField("Teléfono / WhatsApp", max_length=30, blank=True, default="")
    email = models.EmailField("Correo", blank=True, default="")
    secondary_contact = models.CharField("Encargado de Sitio", max_length=120, blank=True, default="")
    secondary_phone = models.CharField("Teléfono Encargado", max_length=30, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")
    created_at = models.DateTimeField("Creado", auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Cliente"
        verbose_name_plural = "Clientes"

    def __str__(self):
        return self.name


class Plant(models.Model):
    PLANT_TYPES = [
        ("residential", "Residencial"),
        ("ci", "C&I Plant (Comercial / Industrial)"),
        ("utility", "Escala / Utility"),
    ]
    UTILITY_PROVIDERS = [
        ("energuate", "Energuate"),
        ("eegsa", "EEGSA"),
        ("eem", "Empresa Eléctrica Municipal"),
        ("otra", "Otra"),
    ]

    client = models.ForeignKey(
        Client,
        on_delete=models.CASCADE,
        related_name="plants",
        verbose_name="Cliente",
    )
    code = models.CharField("ID Planta", max_length=20, blank=True, default="", help_text="Ej. JK-001")
    quote_number = models.CharField("No. Cotización", max_length=40, blank=True, default="")
    manager = models.CharField("Encargado Interno", max_length=100, blank=True, default="")
    stage = models.CharField("Etapa del Proyecto", max_length=60, blank=True, default="Activo en Growatt")
    bidirectional_status = models.CharField("Contador Bidireccional", max_length=60, blank=True, default="")
    nis = models.CharField("NIS", max_length=40, blank=True, default="", help_text="Número de Identificación de Suministro")
    utility_provider = models.CharField("Distribuidora", max_length=20, choices=UTILITY_PROVIDERS, default="energuate")
    name = models.CharField("Nombre de Planta", max_length=120, help_text="Ej. Siglo_21")
    alias = models.CharField("Alias / Proyecto", max_length=150, blank=True, default="", help_text="Ej. Hospital Siglo 21")
    plant_type = models.CharField("Tipo de Planta", max_length=20, choices=PLANT_TYPES, default="ci")

    panel_count = models.PositiveIntegerField("Cantidad de Paneles", default=0)
    panel_wattage = models.PositiveIntegerField(
        "Potencia por Panel (W)",
        default=635,
        help_text="Ej. 635W (editable si se instalan paneles de otra capacidad)",
    )
    installed_kwp = models.DecimalField("Potencia Paneles (kWp)", max_digits=10, decimal_places=2, default=0)
    installation_date = models.DateField("Fecha de Instalación", null=True, blank=True)
    warranty_end_date = models.DateField("Fin de Garantía", null=True, blank=True)

    city = models.CharField("Ciudad / Municipio", max_length=100, blank=True, default="Chiquimula")
    address = models.CharField("Dirección", max_length=255, blank=True, default="")
    latitude = models.DecimalField("Latitud", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("Longitud", max_digits=9, decimal_places=6, null=True, blank=True)

    tariff_gtq = models.DecimalField("Tarifa (Q / kWh)", max_digits=8, decimal_places=4, default=1.3211)
    tariff_note = models.CharField("Tipo de Tarifa", max_length=80, blank=True, default="", help_text="Ej. Autoproductor, Demanda, Social")
    investment_gtq = models.DecimalField("Inversión Total (Q)", max_digits=14, decimal_places=2, default=0, help_text="Opcional, para calcular ROI")

    maintenance_interval_days = models.PositiveIntegerField("Frecuencia Mantenimiento (días)", default=180)
    last_maintenance_date = models.DateField("Último Mantenimiento", null=True, blank=True)
    next_maintenance_date = models.DateField("Próximo Mantenimiento", null=True, blank=True)
    last_contacted_at = models.DateTimeField("Último Contacto WhatsApp", null=True, blank=True)
    last_contacted_by = models.CharField("Contactado por", max_length=80, blank=True, default="")

    class Meta:
        ordering = ["client__name", "name"]
        verbose_name = "Planta / Proyecto"
        verbose_name_plural = "Plantas / Proyectos"

    def save(self, *args, **kwargs):
        if self.panel_count and self.panel_wattage:
            self.installed_kwp = (Decimal(self.panel_count) * Decimal(self.panel_wattage)) / Decimal("1000")
        base_date = self.last_maintenance_date or self.installation_date
        if base_date and not self.next_maintenance_date:
            self.next_maintenance_date = base_date + timedelta(days=self.maintenance_interval_days)
        super().save(*args, **kwargs)

    @property
    def total_inverter_kw(self):
        return sum((d.nominal_kw for d in self.devices.all()), Decimal("0"))

    @property
    def days_until_maintenance(self):
        if not self.next_maintenance_date:
            return None
        return (self.next_maintenance_date - timezone.localdate()).days

    @property
    def maintenance_status(self):
        days = self.days_until_maintenance
        if days is None:
            return "sin_fecha"
        if days < 0:
            return "vencido"
        if days <= 15:
            return "proximo"
        return "al_dia"

    @property
    def whatsapp_url(self):
        raw = self.client.phone or self.client.secondary_phone or ""
        digits = re.sub(r"\D", "", raw)
        if not digits:
            return ""
        if len(digits) == 8:
            digits = f"502{digits}"
        plant_label = self.alias or self.name
        msg = (
            f"Hola {self.client.name}, le saludamos de JK Energy. "
            f"Le contactamos para dar seguimiento al mantenimiento preventivo de su sistema solar "
            f"{plant_label}. ¿Qué día le queda mejor para agendar la visita?"
        )
        return f"https://wa.me/{digits}?text={quote(msg)}"

    @property
    def has_coords(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def google_maps_url(self):
        if not self.has_coords:
            return ""
        return f"https://www.google.com/maps/search/?api=1&query={float(self.latitude):.6f},{float(self.longitude):.6f}"

    @property
    def waze_url(self):
        if not self.has_coords:
            return ""
        return f"https://waze.com/ul?ll={float(self.latitude):.6f},{float(self.longitude):.6f}&navigate=yes"

    @property
    def share_location_whatsapp_url(self):
        if not self.has_coords:
            return ""
        plant_label = self.alias or self.name
        addr = self.address or self.city
        msg = (
            f"Ubicación de proyecto JK Energy:\n"
            f"Planta: {plant_label}\n"
            f"Cliente: {self.client.name}\n"
            f"Dirección: {addr}\n"
            f"Mapa: {self.google_maps_url}"
        )
        return f"https://wa.me/?text={quote(msg)}"

    def __str__(self):
        display_name = self.alias or self.name
        return f"{display_name} ({self.client.name})"


class MaintenanceLog(models.Model):
    SERVICE_TYPES = [
        ("preventive", "Preventivo / Limpieza"),
        ("corrective", "Correctivo / Baja Producción"),
        ("inspection", "Inspección General"),
    ]

    plant = models.ForeignKey(Plant, on_delete=models.CASCADE, related_name="maintenances", verbose_name="Planta")
    service_date = models.DateField("Fecha del Servicio", default=timezone.localdate)
    service_type = models.CharField("Tipo de Servicio", max_length=20, choices=SERVICE_TYPES, default="preventive")
    technician = models.CharField("Técnico Responsable", max_length=100, blank=True, default="")
    notes = models.TextField("Trabajo Realizado / Observaciones", blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-service_date", "-id"]
        verbose_name = "Registro de Mantenimiento"
        verbose_name_plural = "Historial de Mantenimientos"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.plant.last_maintenance_date or self.service_date >= self.plant.last_maintenance_date:
            self.plant.last_maintenance_date = self.service_date
            self.plant.next_maintenance_date = self.service_date + timedelta(
                days=self.plant.maintenance_interval_days
            )
            self.plant.save(update_fields=["last_maintenance_date", "next_maintenance_date"])

    def __str__(self):
        return f"{self.plant} - {self.service_date}"


class Device(models.Model):
    device_sn = models.CharField("Serie Inversor", max_length=64, primary_key=True)
    datalog_sn = models.CharField("Datalogger", max_length=64)
    device_type = models.CharField("Tipo", max_length=32)
    label = models.CharField("Etiqueta Física", max_length=80, blank=True, default="", help_text="Ej. Inversor 1 - Tablero Norte")
    nominal_kw = models.DecimalField("Capacidad Inversor (kW)", max_digits=8, decimal_places=2, default=0)
    plant = models.ForeignKey(
        Plant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="devices",
        db_column="plant_id",
        verbose_name="Planta / Proyecto",
    )
    api_create_date = models.DateTimeField("Fecha Registro API", null=True, blank=True)
    synced_at = models.DateTimeField("Última Sincronización", null=True, blank=True)

    class Meta:
        managed = False
        db_table = "devices"
        ordering = ["plant__client__name", "plant__name", "device_sn"]
        verbose_name = "Equipo"
        verbose_name_plural = "Equipos"

    def __str__(self):
        return f"{self.device_sn} ({self.device_type})"


class DailyReading(models.Model):
    device = models.ForeignKey(
        Device,
        on_delete=models.CASCADE,
        related_name="readings",
        db_column="device_sn",
        verbose_name="Equipo",
    )
    reading_date = models.DateField("Fecha", default=timezone.localdate)
    pac_watts = models.DecimalField("Potencia Actual (W)", max_digits=12, decimal_places=2, default=0)
    eac_today = models.DecimalField("Energía Hoy (kWh)", max_digits=12, decimal_places=2, default=0)
    eac_total = models.DecimalField("Energía Total (kWh)", max_digits=14, decimal_places=2, default=0)
    temp_c = models.DecimalField("Temperatura (°C)", max_digits=6, decimal_places=2, default=0)
    fault_code = models.IntegerField("Código Falla", default=0)
    warn_code = models.IntegerField("Código Alerta", default=0)
    status = models.IntegerField("Estado API", default=0)
    updated_at = models.DateTimeField("Actualizado", auto_now=True)

    class Meta:
        unique_together = ("device", "reading_date")
        ordering = ["-reading_date", "device"]
        verbose_name = "Lectura Diaria"
        verbose_name_plural = "Lecturas Diarias"

    def __str__(self):
        return f"{self.device_id} | {self.reading_date} | {self.eac_today} kWh"
