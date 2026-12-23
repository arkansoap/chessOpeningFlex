"""Schemas of what the repertoire and training routes receive."""

from typing import Literal

from ninja import Field, Schema


class EntryIn(Schema):
    """The move I play in the position reached by `line` (or given by `fen`)."""

    line: str | None = None
    fen: str | None = None
    move: str
    comment: str | None = None
    source: str = "manual"
    # Also put my earlier moves of the line into the repertoire, where it has none.
    fill: bool = True


class RepertoireIn(Schema):
    name: str
    color: Literal["white", "black"]


class RepertoireRenameIn(Schema):
    name: str


class BranchIn(Schema):
    """The branch starting at the position reached by `line`, sent to `target`."""

    line: str | None = None
    target: int
    mode: Literal["move", "copy"] = "move"


class EntryCommentIn(Schema):
    comment: str | None = None


class AdoptIn(Schema):
    min_games: int = Field(3, ge=1, le=100)
    min_share: float = Field(0.5, ge=0, le=1)
    max_loss: float = Field(5.0, ge=0, le=100)
    require_eval: bool = False
    dry_run: bool = True


class AnswerIn(Schema):
    entry_id: int
    move: str = ""
    reveal: bool = False
    # Training one repertoire: only its own move is right.
    strict: bool = False


TrainingColor = Literal["white", "black", "any"]
TrainingMode = Literal["due", "all"]
