from django.contrib import admin

from .models import ExplorerCache


@admin.register(ExplorerCache)
class ExplorerCacheAdmin(admin.ModelAdmin):
    list_display = ["cache_key", "fetched_at"]
