"""Ports for the sales tests that need no other slice."""

from gorbusha.core.ports.directory import PortDirectory


def no_origins() -> PortDirectory:
    """An installed directory without a slice that wrote sales of its own."""
    directory = PortDirectory()
    directory.install([])
    return directory
