from django.contrib import admin

from .models import GameScan, MissedTactic, Puzzle, PuzzleAttempt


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
    list_display = ("game", "ply", "valid", "reason", "themes", "srs_level", "due_at", "reviews")
    list_filter = ("valid",)
    raw_id_fields = ("game",)


@admin.register(PuzzleAttempt)
class PuzzleAttemptAdmin(admin.ModelAdmin):
    list_display = ("attempted_at", "puzzle", "success", "slower")
    list_filter = ("success",)
    raw_id_fields = ("puzzle",)
