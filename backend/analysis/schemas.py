"""Schemas of what the analysis routes receive."""

from ninja import Field, Schema


class AnalysisRunIn(Schema):
    min_games: int = Field(2, ge=1, le=50)


class EvaluateIn(Schema):
    line: str | None = None
    fen: str | None = None
    depth: int | None = Field(None, ge=1, le=30)
