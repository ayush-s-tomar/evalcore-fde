"""The ONLY thing an application has to implement to be evaluated: a Connector."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from .testset import Case


@dataclass
class Response:
    output: dict = field(default_factory=dict)
    latency_ms: float | None = None  # runner fills this in if the connector doesn't
    ttft_ms: float | None = None     # time to first token, if streaming
    error: str | None = None


class Connector(ABC):
    name: str = "connector"

    def describe(self) -> dict:
        """Everything that defines the target (model pins, k, flags). Goes into the report + run fingerprint."""
        return {"name": self.name}

    @abstractmethod
    def invoke(self, case: Case) -> Response: ...
