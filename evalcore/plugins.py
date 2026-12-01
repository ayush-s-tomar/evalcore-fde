"""Plugin registry. Adding an application = register one AppPlugin. The core never changes."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .checks import CaseCheck, RunCheck
from .connector import Connector


@dataclass
class AppPlugin:
    name: str
    make_connector: Callable[[dict], Connector]
    case_checks: Callable[[], list[CaseCheck]]
    run_checks: Callable[[], list[RunCheck]]
    default_thresholds: dict


REGISTRY: dict[str, AppPlugin] = {}


def register(plugin: AppPlugin):
    REGISTRY[plugin.name] = plugin
    return plugin


def get(name: str) -> AppPlugin:
    if name not in REGISTRY:
        raise KeyError(f"unknown app '{name}'. Registered: {sorted(REGISTRY)}")
    return REGISTRY[name]
