"""Backward-compatible import shim. Prefer ``jarvis.config`` in new code."""
from jarvis.config import Config, load_config

__all__ = ["Config", "load_config"]
