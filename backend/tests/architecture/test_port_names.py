"""A slice's contracts publish its own ports only, each named for the slice (ADR 0119).

A port's name is where its declaration lives: a key named after another slice, or another
slice's key passed on, would let a caller depend on a slice it never named.
"""

import importlib
import pkgutil
from pathlib import Path

import pytest

from gorbusha import features
from gorbusha.core.ports.keys import PortKey

# Срезу без портов и событий контракт не нужен: такого пакета у него нет.
SLICES = sorted(path.parent.name for path in Path(features.__path__[0]).glob("*/contracts*"))


def ports_of(slice_name: str) -> set[str]:
    """The names of the ports visible in the slice's contracts."""
    contracts = importlib.import_module(f"{features.__name__}.{slice_name}.contracts")
    inner = pkgutil.walk_packages(getattr(contracts, "__path__", ()), f"{contracts.__name__}.")
    modules = [contracts, *(importlib.import_module(found.name) for found in inner)]
    return {
        value.name
        for module in modules
        for value in vars(module).values()
        if isinstance(value, PortKey)
    }


@pytest.mark.parametrize("slice_name", SLICES)
def test_the_ports_are_the_slice_s_own(slice_name: str) -> None:
    foreign = {name for name in ports_of(slice_name) if not name.startswith(f"{slice_name}.")}

    assert foreign == set()
