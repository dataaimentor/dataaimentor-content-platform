"""Copyright QA agent + rectify loop (never kill the reel)."""
from .checker import CopyrightQAAgent, licence_ok
from .rectify import rectify_loop

__all__ = ["CopyrightQAAgent", "licence_ok", "rectify_loop"]
