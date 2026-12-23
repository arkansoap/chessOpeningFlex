from django.contrib import admin

from .models import GameScan, MissedTactic


@admin.register(GameScan)
class GameScanAdmin(admin.ModelAdmin):
    list_display = ("game", "depth", "scanned_at")
    raw_id_fields = ("game",)


@admin.register(MissedTactic)
class MissedTacticAdmin(admin.ModelAdmin):
    list_display = ("game", "ply", "played_san", "best_san", "cost")
    raw_id_fields = ("game",)
