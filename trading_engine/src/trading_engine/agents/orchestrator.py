"""Pluggable orchestration for an eight-role adversarial trading council.

This layer deliberately has no LLM or exchange dependency. Concrete agents can
wrap different model providers later; the orchestrator owns the debate sequence,
identity checks, risk veto and auditable transcript.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Mapping, Protocol, Sequence

from trading_engine.risk import RiskLimits, evaluate_proposed_position

from trading_engine.agents.debate import (
    AGENT_ROLES,
    Critique,
    DebateVerdict,
    Proposal,
    Revision,
    TribunalVote,
    resolve_debate,
)

TRIBUNAL_ROLES = (
    "Market Analyst",
    "Technical Analyst",
    "Quant Analyst",
    "Chief Judge",
)


class DebateAgent(Protocol):
    """Contract implemented by each independent specialist/model adapter."""

    role: str

    def propose(self, market_snapshot: Mapping[str, object]) -> Proposal: ...

    def critique(
        self, market_snapshot: Mapping[str, object], proposals: Sequence[Proposal]
    ) -> Sequence[Critique]: ...

    def revise(
        self, market_snapshot: Mapping[str, object], proposal: Proposal,
        critiques: Sequence[Critique],
    ) -> Revision: ...

    def vote(
        self, market_snapshot: Mapping[str, object],
        proposals: Sequence[Proposal], critiques: Sequence[Critique],
        revisions: Sequence[Revision],
    ) -> TribunalVote: ...

    def risk_veto(
        self, market_snapshot: Mapping[str, object],
        proposals: Sequence[Proposal], critiques: Sequence[Critique],
        revisions: Sequence[Revision],
    ) -> bool: ...


@dataclass(frozen=True)
class DebateTranscript:
    proposals: tuple[Proposal, ...]
    critiques: tuple[Critique, ...]
    revisions: tuple[Revision, ...]
    tribunal_votes: tuple[TribunalVote, ...]
    risk_veto: bool
    verdict: DebateVerdict
    deterministic_risk_approved: bool = True
    deterministic_risk_reason: str = "No BUY decision requiring position sizing."


def _snapshot_copy(snapshot: Mapping[str, object]) -> Mapping[str, object]:
    """Give each agent an isolated copy so nested mutations cannot leak."""
    return deepcopy(dict(snapshot))


def run_debate(
    *,
    agents: Sequence[DebateAgent],
    market_snapshot: Mapping[str, object],
    risk_context: Mapping[str, object] | None = None,
    risk_limits: RiskLimits | None = None,
) -> DebateTranscript:
    """Run one complete debate. Any malformed agent response fails closed."""
    by_role: dict[str, DebateAgent] = {}
    for agent in agents:
        role = agent.role.strip()
        if role in by_role:
            raise ValueError(f"Duplicate agent role: {role}")
        by_role[role] = agent

    missing = set(AGENT_ROLES) - set(by_role)
    extra = set(by_role) - set(AGENT_ROLES)
    if missing or extra:
        raise ValueError(
            f"Council must contain exactly eight roles; missing={sorted(missing)}, "
            f"unexpected={sorted(extra)}"
        )

    ordered = [by_role[role] for role in AGENT_ROLES]

    # Each specialist forms an initial view before seeing anyone else's proposal.
    proposals = tuple(agent.propose(_snapshot_copy(market_snapshot)) for agent in ordered)
    for agent, proposal in zip(ordered, proposals, strict=True):
        if proposal.agent != agent.role:
            raise ValueError(f"{agent.role} returned a proposal under another identity")

    # Cross-examination: each agent can challenge claims from other specialists.
    critiques: list[Critique] = []
    for agent in ordered:
        for critique in agent.critique(_snapshot_copy(market_snapshot), proposals):
            if critique.critic != agent.role:
                raise ValueError(f"{agent.role} returned a critique under another identity")
            if critique.target not in by_role:
                raise ValueError(f"Critique targets unknown role: {critique.target}")
            critiques.append(critique)

    # Every specialist gets a chance to defend, revise or explicitly retain a view.
    revisions: list[Revision] = []
    for agent, proposal in zip(ordered, proposals, strict=True):
        relevant = tuple(c for c in critiques if c.target == agent.role)
        revision = agent.revise(_snapshot_copy(market_snapshot), proposal, relevant)
        if revision.agent != agent.role or revision.original_action != proposal.action:
            raise ValueError(f"{agent.role} returned an inconsistent revision")
        if not 0.0 <= revision.confidence <= 1.0:
            raise ValueError(f"{agent.role} returned invalid revision confidence")
        if not revision.response_to_critique.strip():
            raise ValueError(f"{agent.role} must explain its response to criticism")
        revisions.append(revision)

    revision_tuple = tuple(revisions)
    critique_tuple = tuple(critiques)

    # The tribunal is a separate panel. Duplicate identities are rejected again
    # by resolve_debate, so a malformed panel cannot manufacture a majority.
    votes = tuple(
        by_role[role].vote(_snapshot_copy(market_snapshot), proposals, critique_tuple, revision_tuple)
        for role in TRIBUNAL_ROLES
    )
    for role, vote in zip(TRIBUNAL_ROLES, votes, strict=True):
        if vote.judge != role or not vote.rationale.strip():
            raise ValueError(f"{role} returned an invalid tribunal vote")

    # Risk Guardian has an unconditional veto and cannot be overruled by votes.
    veto = by_role["Risk Guardian"].risk_veto(
        _snapshot_copy(market_snapshot), proposals, critique_tuple, revision_tuple
    )
    verdict = resolve_debate(
        proposals=list(proposals),
        critiques=list(critique_tuple),
        revisions=list(revision_tuple),
        tribunal_votes=list(votes),
        risk_veto=veto,
    )

    # Independent local gate: model consensus can never replace account-risk checks.
    deterministic_approved = True
    deterministic_reason = "No BUY decision requiring position sizing."
    if verdict.approved and verdict.action == "BUY":
        if risk_context is None or risk_limits is None:
            deterministic_approved = False
            deterministic_reason = (
                "Missing independent account-risk context or configured risk limits."
            )
        else:
            try:
                decision = evaluate_proposed_position(
                    equity_quote=risk_context.get("equity_quote"),
                    proposed_quote=risk_context.get("proposed_quote"),
                    daily_pnl_quote=risk_context.get("daily_pnl_quote"),
                    limits=risk_limits,
                )
                deterministic_approved = decision.approved
                deterministic_reason = decision.reason
            except (AttributeError, TypeError, ValueError) as exc:
                deterministic_approved = False
                deterministic_reason = f"Invalid independent risk context: {exc}"
        if not deterministic_approved:
            verdict = DebateVerdict(
                action="WAIT",
                approved=False,
                reason=f"Deterministic risk gate blocked BUY: {deterministic_reason}",
                dissent=verdict.dissent + (deterministic_reason,),
                proposal_count=verdict.proposal_count,
                critique_count=verdict.critique_count,
                revision_count=verdict.revision_count,
            )

    return DebateTranscript(
        proposals=proposals,
        critiques=critique_tuple,
        revisions=revision_tuple,
        tribunal_votes=votes,
        risk_veto=veto,
        deterministic_risk_approved=deterministic_approved,
        deterministic_risk_reason=deterministic_reason,
        verdict=verdict,
    )
