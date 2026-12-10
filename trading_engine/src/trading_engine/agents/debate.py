"""Structured adversarial debate protocol.

Defines agent contracts and debate sequence. It does not call an LLM, connect to
an exchange, or place orders. A provider layer will supply independent analyses.
"""
from dataclasses import dataclass
from math import isfinite
from typing import Literal

Action = Literal["BUY", "CLOSE", "WAIT"]
Severity = Literal["low", "medium", "high", "critical"]

AGENT_ROLES = (
    "Market Analyst", "Bullish Analyst", "Bearish Analyst", "Technical Analyst",
    "Quant Analyst", "Devil's Advocate", "Risk Guardian", "Chief Judge",
)

@dataclass(frozen=True)
class Proposal:
    agent: str
    action: Action
    confidence: float
    thesis: str
    evidence: tuple[str, ...]
    invalidation: str

    def __post_init__(self) -> None:
        if self.agent not in AGENT_ROLES or self.action not in ("BUY", "CLOSE", "WAIT"):
            raise ValueError("proposal must use a known agent and valid action")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)) or not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be a finite number between 0 and 1")
        if not isinstance(self.thesis, str) or not self.thesis.strip() or not isinstance(self.invalidation, str) or not self.invalidation.strip():
            raise ValueError("thesis and invalidation must be explicit")

@dataclass(frozen=True)
class Critique:
    critic: str
    target: str
    objection: str
    evidence: tuple[str, ...]
    severity: Severity
    requires_revision: bool = True

    def __post_init__(self) -> None:
        if self.critic not in AGENT_ROLES or self.target not in AGENT_ROLES:
            raise ValueError("critique must identify known council roles")
        if self.critic == self.target:
            raise ValueError("An agent cannot be its own adversarial reviewer.")
        if self.severity not in ("low", "medium", "high", "critical"):
            raise ValueError("critique severity is invalid")
        if not isinstance(self.objection, str) or not self.objection.strip():
            raise ValueError("A critique must contain a concrete objection.")

@dataclass(frozen=True)
class Revision:
    agent: str
    original_action: Action
    revised_action: Action
    confidence: float
    response_to_critique: str
    unresolved_objections: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.agent not in AGENT_ROLES or self.original_action not in ("BUY", "CLOSE", "WAIT") or self.revised_action not in ("BUY", "CLOSE", "WAIT"):
            raise ValueError("revision must use a known agent and valid actions")
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)) or not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("revision confidence must be a finite number between 0 and 1")
        if not isinstance(self.response_to_critique, str) or not self.response_to_critique.strip():
            raise ValueError("revision response must be explicit")

@dataclass(frozen=True)
class TribunalVote:
    judge: str
    action: Action
    rationale: str
    unresolved_critical_risks: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.judge, str) or not self.judge.strip() or self.action not in ("BUY", "CLOSE", "WAIT"):
            raise ValueError("tribunal vote must have a named judge and valid action")
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("tribunal vote rationale must be explicit")

@dataclass(frozen=True)
class DebateVerdict:
    action: Action
    approved: bool
    reason: str
    dissent: tuple[str, ...]
    proposal_count: int
    critique_count: int
    revision_count: int

def resolve_debate(*, proposals: list[Proposal], critiques: list[Critique],
                   revisions: list[Revision], tribunal_votes: list[TribunalVote],
                   risk_veto: bool) -> DebateVerdict:
    """Resolve a completed debate; uncertainty and critical risk default to WAIT."""
    if risk_veto:
        return DebateVerdict("WAIT", False, "Risk Guardian veto: no trade may proceed.",
            tuple(v.rationale for v in tribunal_votes), len(proposals), len(critiques), len(revisions))
    judges = [vote.judge.strip() for vote in tribunal_votes]
    if len(tribunal_votes) < 3 or len(set(judges)) != len(judges) or any(not j for j in judges):
        return DebateVerdict("WAIT", False,
            "At least three distinct, named tribunal judges are required.",
            tuple(v.rationale for v in tribunal_votes), len(proposals), len(critiques), len(revisions))
    critical = tuple(risk for vote in tribunal_votes for risk in vote.unresolved_critical_risks)
    critical += tuple(c.objection for c in critiques if c.severity == "critical")
    critical += tuple(
        objection for revision in revisions for objection in revision.unresolved_objections
    )
    if critical:
        return DebateVerdict("WAIT", False, "Unresolved critical objections remain.",
            critical, len(proposals), len(critiques), len(revisions))
    counts = {action: sum(v.action == action for v in tribunal_votes)
              for action in ("BUY", "CLOSE", "WAIT")}
    winner = max(counts, key=counts.get)
    if counts[winner] <= len(tribunal_votes) / 2 or winner == "WAIT":
        return DebateVerdict("WAIT", False, "No strict majority for a trade; defaulting to WAIT.",
            tuple(v.rationale for v in tribunal_votes), len(proposals), len(critiques), len(revisions))
    return DebateVerdict(winner, True,
        "Strict tribunal majority; independent risk gate still applies.",
        tuple(v.rationale for v in tribunal_votes if v.action != winner),
        len(proposals), len(critiques), len(revisions))
