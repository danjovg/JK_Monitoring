from django.db import models


class Device(models.Model):
    device_sn = models.CharField("Serie Inversor", max_length=64, primary_key=True)
    datalog_sn = models.CharField("Datalogger", max_length=64)
    device_type = models.CharField("Tipo", max_length=32)
    client_name = models.CharField("Cliente", max_length=120, blank=True, default="")
    house_name = models.CharField("Casa / Planta", max_length=120, blank=True, default="")
    location = models.CharField("Ubicación", max_length=150, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")
    api_create_date = models.DateTimeField("Fecha Registro", null=True, blank=True)
    synced_at = models.DateTimeField("Última Sincronización", null=True, blank=True)

    class Meta:
        managed = False
        db_table = "devices"
        ordering = ["client_name", "device_sn"]
        verbose_name = "Equipo"
        verbose_name_plural = "Equipos"

    def __str__(self):
        return f"{self.client_name or 'Sin asignar'} - {self.device_sn}"
