"""Checks. A CaseCheck scores one case; a RunCheck scores the whole run (AUC, MRR, drift ...)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .connector import Response
from .testset import Case
from .verdict import Verdict


class CaseCheck(ABC):
    name: str

    @abstractmethod
    def run(self, case: Case, response: Response) -> Verdict: ...


class RunCheck(ABC):
    name: str

    @abstractmethod
    def run(self, cases: list[Case], responses: dict[str, Response], seed: int) -> list[Verdict]: ...
