from django.contrib import admin

from .models import PositionEval


@admin.register(PositionEval)
class PositionEvalAdmin(admin.ModelAdmin):
    list_display = ["key", "depth", "cp", "mate", "best_san", "updated_at"]
    search_fields = ["key"]
