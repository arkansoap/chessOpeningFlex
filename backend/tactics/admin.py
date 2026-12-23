from django.contrib import admin

from .models import GameScan, MissedTactic, Puzzle


@admin.register(GameScan)
class GameScanAdmin(admin.ModelAdmin):
    list_display = ("game", "depth", "scanned_at")
    raw_id_fields = ("game",)


@admin.register(MissedTactic)
class MissedTacticAdmin(admin.ModelAdmin):
    list_display = ("game", "ply", "played_san", "best_san", "cost")
    raw_id_fields = ("game",)


@admin.register(Puzzle)
class PuzzleAdmin(admin.ModelAdmin):
    list_display = ("game", "ply", "valid", "reason", "themes", "created_at")
    list_filter = ("valid",)
    raw_id_fields = ("game",)
