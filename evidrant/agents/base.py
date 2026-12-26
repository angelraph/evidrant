from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..claims import Claim
from ..dataset import Comparison
from ..ledger import Settlement
from ..skeptic import Verdict


@dataclass
class Brief:
    agent: str
    lever: str
    cmp: Comparison
    settlement: Settlement
    accepted: list[Claim]
    refused: list[str]          # causes already turned down, with the reason


@dataclass
class Finding:
    claims: list[Claim]
    note: str
    by: str = "rules"           # "rules" or the model's name
    steps: list[dict] = field(default_factory=list)
    usage: dict = field(default_factory=dict)


class AgentFailure(Exception):
    def __init__(self, kind: str, message: str, usage: dict | None = None):
        super().__init__(message)
        self.kind, self.usage = kind, usage or {}


class Team(Protocol):
    def investigate(self, brief: Brief) -> Finding: ...
    def challenge(self, claim: Claim, verdict: Verdict) -> tuple[Claim, Verdict, dict]: ...
