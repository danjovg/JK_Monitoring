from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from monitoring import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("sync-now/", views.sync_now, name="sync_now"),
    path("operador/", views.operator_panel, name="operator_panel"),
    path("alertas/", views.alerts_center, name="alerts"),
    path("planta/<int:plant_id>/", views.plant_detail, name="plant_detail"),
    path("planta/<int:plant_id>/contactado/", views.mark_contacted, name="mark_contacted"),
    path("planta/<int:plant_id>/csv/", views.plant_export_csv, name="plant_export_csv"),
    path("planta/<int:plant_id>/reporte/", views.plant_report_pdf, name="plant_report_pdf"),
    path("clientes/", views.clients_list, name="clients"),
    path("mantenimientos/", views.maintenance_list, name="maintenances"),
]
