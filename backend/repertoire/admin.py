from django.contrib import admin

from .models import Repertoire, RepertoireEntry, ReviewLog


@admin.register(Repertoire)
class RepertoireAdmin(admin.ModelAdmin):
    list_display = ["name", "color"]


@admin.register(RepertoireEntry)
class RepertoireEntryAdmin(admin.ModelAdmin):
    list_display = ["repertoire", "line_san", "move_san", "source", "srs_level", "due_at"]
    list_filter = ["repertoire", "source", "srs_level"]
    search_fields = ["line_san", "move_san", "comment"]


@admin.register(ReviewLog)
class ReviewLogAdmin(admin.ModelAdmin):
    list_display = ["reviewed_at", "color", "entry_id", "correct"]
    list_filter = ["color", "correct"]
