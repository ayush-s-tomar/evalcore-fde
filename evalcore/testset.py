"""Frozen, versioned test sets.

  * Published => immutable. Any edit means fork() -> new version (new checksum).
  * Cases an LLM generated start unreviewed; publish() is refused until a person reviewed every one.
  * Checksum = SHA-256 of the canonical JSON; verify() detects tampering before every run.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field


class FrozenError(Exception):
    pass


class UnreviewedCasesError(Exception):
    def __init__(self, ids):
        self.ids = list(ids)
        super().__init__(f"Publish refused: {len(self.ids)} case(s) not reviewed: {self.ids}")


class ChecksumMismatch(Exception):
    pass


@dataclass
class Case:
    id: str
    input: dict
    expected: dict = field(default_factory=dict)
    origin: str = "human"  # "human" | "llm"
    reviewed: bool | None = None
    reviewer: str | None = None

    def __post_init__(self):
        if self.origin not in ("human", "llm"):
            raise ValueError("origin must be 'human' or 'llm'")
        if self.reviewed is None:
            self.reviewed = self.origin == "human"  # LLM-made cases start unreviewed

    def to_dict(self) -> dict:
        return {"id": self.id, "input": self.input, "expected": self.expected,
                "origin": self.origin, "reviewed": self.reviewed, "reviewer": self.reviewer}


class TestSet:
    __test__ = False  # not a pytest class

    def __init__(self, name, version=1, cases=None, status="draft", checksum=None, parent_checksum=None):
        self.name, self.version = name, version
        self.cases: list[Case] = list(cases or [])
        self.status, self.checksum, self.parent_checksum = status, checksum, parent_checksum

    def _require_draft(self):
        if self.status == "published":
            raise FrozenError(f"{self.name}@v{self.version} is published and frozen. Use fork() to create a new version.")

    def add_case(self, case: Case):
        self._require_draft()
        if any(c.id == case.id for c in self.cases):
            raise ValueError(f"duplicate case id {case.id}")
        self.cases.append(case)

    def update_case(self, case_id, **fields):
        self._require_draft()
        c = self._get(case_id)
        for k, v in fields.items():
            setattr(c, k, v)
        if c.origin == "llm" and ({"input", "expected"} & set(fields)):
            c.reviewed, c.reviewer = False, None  # edited LLM case needs a fresh human review

    def review(self, case_ids, reviewer: str):
        self._require_draft()
        if not reviewer:
            raise ValueError("reviewer name required")
        for cid in case_ids:
            c = self._get(cid)
            c.reviewed, c.reviewer = True, reviewer

    def _get(self, case_id) -> Case:
        for c in self.cases:
            if c.id == case_id:
                return c
        raise KeyError(case_id)

    def canonical(self) -> str:
        body = {"name": self.name, "version": self.version, "parent_checksum": self.parent_checksum,
                "cases": [c.to_dict() for c in sorted(self.cases, key=lambda c: c.id)]}
        return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def publish(self):
        self._require_draft()
        if not self.cases:
            raise ValueError("cannot publish an empty test set")
        unreviewed = [c.id for c in self.cases if not c.reviewed]
        if unreviewed:
            raise UnreviewedCasesError(unreviewed)
        self.checksum = hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()
        self.status = "published"
        return self.checksum

    def verify(self):
        """Called before every run: only published, untampered sets may run."""
        if self.status != "published":
            raise FrozenError(f"{self.name}@v{self.version} is a draft; publish it before running")
        if hashlib.sha256(self.canonical().encode("utf-8")).hexdigest() != self.checksum:
            raise ChecksumMismatch(f"{self.name}@v{self.version} content does not match its checksum")

    def fork(self) -> "TestSet":
        """New draft, version+1, same cases (kept reviewed), linked to the parent checksum."""
        return TestSet(self.name, self.version + 1, copy.deepcopy(self.cases), "draft", None, self.checksum)

    def to_dict(self) -> dict:
        return {"name": self.name, "version": self.version, "status": self.status,
                "checksum": self.checksum, "parent_checksum": self.parent_checksum,
                "cases": [c.to_dict() for c in self.cases]}

    @classmethod
    def from_dict(cls, d: dict) -> "TestSet":
        return cls(d["name"], d["version"], [Case(**c) for c in d["cases"]],
                   d["status"], d.get("checksum"), d.get("parent_checksum"))
