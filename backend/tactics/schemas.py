"""Schemas of what the tactics routes receive."""

from ninja import Schema


class AttemptIn(Schema):
    success: bool
    # Solved, but by a mate longer than the solution's.
    slower: bool = False
