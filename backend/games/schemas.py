"""Schemas of what the games routes receive.

Responses are plain dictionaries built by the services; their shape is mirrored in
`frontend/src/api/types.ts`.
"""

from datetime import date
from typing import Literal

from ninja import Field, Schema

from .tree import TIME_CLASSES, GameFilters

Color = Literal["white", "black"]


class AccountsIn(Schema):
    chesscom: str | None = None
    lichess: str | None = None


class SyncIn(Schema):
    platforms: list[Literal["chesscom", "lichess"]] | None = None
    # On a first import, only go back this many months (None = everything).
    months: int | None = Field(None, ge=1, le=600)


class FiltersQuery(Schema):
    """Query parameters selecting my games; shared by every route that reads them."""

    color: Color = Field(..., description="Side I played")
    time_class: str | None = Field(
        None, description="Comma-separated: bullet,blitz,rapid,classical,daily"
    )
    since: date | None = None
    until: date | None = None
    min_elo: int | None = Field(None, ge=0, description="Minimum opponent rating")
    max_elo: int | None = Field(None, ge=0, description="Maximum opponent rating")
    platform: Literal["chesscom", "lichess", "pgn"] | None = None

    def filters(self) -> GameFilters:
        classes = tuple(c for c in (self.time_class or "").split(",") if c in TIME_CLASSES)
        return GameFilters(
            color=self.color,
            time_classes=classes,
            since=self.since,
            until=self.until,
            min_opponent_elo=self.min_elo,
            max_opponent_elo=self.max_elo,
            platform=self.platform,
        )
