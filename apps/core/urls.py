from django.urls import path
from . import views


urlpatterns = [
    path("ping", views.core_ping),
    path("version", views.core_version),
    path("platform-settings", views.platform_settings),
    path("platform-settings/<int:setting_id>", views.platform_setting_detail),
]
