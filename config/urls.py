from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path
from monitoring import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),
    path("operador/", views.operator_panel, name="operator_panel"),
    path("planta/<int:plant_id>/", views.plant_detail, name="plant_detail"),
    path("clientes/", views.clients_list, name="clients"),
    path("mantenimientos/", views.maintenance_list, name="maintenances"),
]
