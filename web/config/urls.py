from django.contrib import admin
from django.urls import include, path
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from apps.core.views import installer


def health(_request):
    return JsonResponse({"ok": True, "service": "galaxy-core"})


def root(_request):
    return redirect("/installer")


def favicon(_request):
    return HttpResponse(status=204)


urlpatterns = [
    path("", root),
    path("favicon.ico", favicon),
    path("admin/", admin.site.urls),
    path("installer", installer),
    path("api/core/", include("apps.core.urls")),
    path("api/health", health),
]
