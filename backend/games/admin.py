from django.contrib import admin

from .models import Game, SiteAccount


@admin.register(SiteAccount)
class SiteAccountAdmin(admin.ModelAdmin):
    list_display = ["platform", "username", "last_synced_at", "sync_cursor"]


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = ["played_at", "platform", "white", "black", "result", "my_color", "opening_name"]
    list_filter = ["platform", "my_color", "time_class"]
    search_fields = ["white", "black", "opening_name"]
