"""Structured adversarial debate protocol.

Defines agent contracts and debate sequence. It does not call an LLM, connect to
an exchange, or place orders. A provider layer will supply independent analyses.
"""
from dataclasses import dataclass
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
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        if not self.thesis.strip() or not self.invalidation.strip():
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
        if self.critic == self.target:
            raise ValueError("An agent cannot be its own adversarial reviewer.")
        if not self.objection.strip():
            raise ValueError("A critique must contain a concrete objection.")

@dataclass(frozen=True)
class Revision:
    agent: str
    original_action: Action
    revised_action: Action
    confidence: float
    response_to_critique: str
    unresolved_objections: tuple[str, ...] = ()

@dataclass(frozen=True)
class TribunalVote:
    judge: str
    action: Action
    rationale: str
    unresolved_critical_risks: tuple[str, ...] = ()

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
