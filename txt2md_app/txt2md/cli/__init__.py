"""Command-line interface package: `from txt2md.cli import main` gives the CLI entry point."""

from .main import main  # re-exported so callers can write: from txt2md.cli import main

__all__ = ['main']  # names exported by "from txt2md.cli import *"
