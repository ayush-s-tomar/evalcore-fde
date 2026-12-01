"""Honest verdicts. Every check returns one of four statuses with a reason and an evidence pointer.

Rules enforced in code (not by convention):
  * not_applicable and error NEVER carry a numeric value (so they can't be mistaken for 0).
  * every verdict needs a non-empty reason and an evidence pointer.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Status(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    NOT_APPLICABLE = "not_applicable"
    ERROR = "error"  # a crashed check. Counts as a FAIL everywhere.


@dataclass(frozen=True)
class Verdict:
    check: str
    status: Status
    reason: str
    evidence: str  # pointer, e.g. "results/Q17/response/output/retrieved"
    case_id: str | None = None
    value: float | None = None
    ci: tuple[float, float] | None = None

    def __post_init__(self):
        if not self.reason or not self.reason.strip():
            raise ValueError("Verdict needs a reason")
        if not self.evidence or not self.evidence.strip():
            raise ValueError("Verdict needs an evidence pointer")
        if self.status in (Status.NOT_APPLICABLE, Status.ERROR) and (
            self.value is not None or self.ci is not None
        ):
            raise ValueError("not_applicable/error verdicts must not carry a value (never 0)")

    @classmethod
    def passed(cls, check, reason, evidence, **kw):
        return cls(check, Status.PASS, reason, evidence, **kw)

    @classmethod
    def failed(cls, check, reason, evidence, **kw):
        return cls(check, Status.FAIL, reason, evidence, **kw)

    @classmethod
    def na(cls, check, reason, evidence, **kw):
        return cls(check, Status.NOT_APPLICABLE, reason, evidence, **kw)

    @classmethod
    def error(cls, check, reason, evidence, **kw):
        return cls(check, Status.ERROR, reason, evidence, **kw)

    @property
    def counts_as_fail(self) -> bool:
        return self.status in (Status.FAIL, Status.ERROR)

    def to_dict(self) -> dict:
        return {
            "check": self.check, "status": self.status.value, "reason": self.reason,
            "evidence": self.evidence, "case_id": self.case_id, "value": self.value,
            "ci": list(self.ci) if self.ci else None,
        }
