"""
Root routing: the Django admin under /admin/, the API under /api/.

The React interface is served separately (Vite in development, nginx in production);
Django serves no HTML page besides the admin.
"""

from django.contrib import admin
from django.urls import path

from config.api import api

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]
