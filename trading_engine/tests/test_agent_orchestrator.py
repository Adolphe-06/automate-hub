from trading_engine.agents.debate import Critique, Proposal, Revision, TribunalVote
from trading_engine.agents.orchestrator import run_debate

ROLES = (
    "Market Analyst", "Bullish Analyst", "Bearish Analyst", "Technical Analyst",
    "Quant Analyst", "Devil's Advocate", "Risk Guardian", "Chief Judge",
)


class FakeAgent:
    def __init__(self, role, votes=None, veto=False):
        self.role = role
        self.votes = votes or {}
        self.veto = veto

    def propose(self, market_snapshot):
        action = "BUY" if self.role == "Bullish Analyst" else "WAIT"
        return Proposal(
            self.role, action, 0.7, f"{self.role} initial thesis",
            ("fixture evidence",), "new contrary evidence appears",
        )

    def critique(self, market_snapshot, proposals):
        if self.role == "Devil's Advocate":
            return [Critique(
                self.role, "Bullish Analyst", "The bullish case ignores downside volatility.",
                ("volatility elevated",), "high",
            )]
        return []

    def revise(self, market_snapshot, proposal, critiques):
        revised = "WAIT" if critiques else proposal.action
        unresolved = tuple(c.objection for c in critiques)
        return Revision(
            self.role, proposal.action, revised, 0.6,
            "I considered the available objections and state my revised position.",
            unresolved,
        )

    def vote(self, market_snapshot, proposals, critiques, revisions):
        action = self.votes.get(self.role, "WAIT")
        return TribunalVote(self.role, action, f"Independent reasoning from {self.role}")

    def risk_veto(self, market_snapshot, proposals, critiques, revisions):
        return self.veto


def council(votes=None, veto=False):
    return [FakeAgent(role, votes=votes, veto=veto) for role in ROLES]


def test_orchestrator_runs_eight_roles_and_records_full_debate():
    votes = {
        "Market Analyst": "BUY",
        "Technical Analyst": "BUY",
        "Quant Analyst": "BUY",
        "Chief Judge": "WAIT",
    }
    transcript = run_debate(agents=council(votes), market_snapshot={"symbol": "BTCUSDT"})
    assert len(transcript.proposals) == 8
    assert len(transcript.critiques) == 1
    assert len(transcript.revisions) == 8
    assert len(transcript.tribunal_votes) == 4
    # A criticism explicitly left unresolved must block an otherwise positive vote.
    assert transcript.verdict.action == "WAIT"
    assert transcript.verdict.approved is False
    assert "unresolved" in transcript.verdict.reason.lower()


def test_risk_guardian_veto_overrides_unanimous_tribunal():
    votes = {role: "BUY" for role in (
        "Market Analyst", "Technical Analyst", "Quant Analyst", "Chief Judge"
    )}
    transcript = run_debate(
        agents=council(votes, veto=True), market_snapshot={"symbol": "BTCUSDT"}
    )
    assert transcript.risk_veto is True
    assert transcript.verdict.action == "WAIT"
    assert transcript.verdict.approved is False


def test_council_requires_exactly_eight_roles():
    try:
        run_debate(agents=council()[:-1], market_snapshot={})
    except ValueError as exc:
        assert "exactly eight roles" in str(exc)
    else:
        raise AssertionError("Incomplete council must be rejected")


def test_duplicate_roles_are_rejected():
    agents = council()
    agents[-1] = FakeAgent("Market Analyst")
    try:
        run_debate(agents=agents, market_snapshot={})
    except ValueError as exc:
        assert "Duplicate agent role" in str(exc)
    else:
        raise AssertionError("Duplicate role must be rejected")


def test_agent_cannot_impersonate_another_role():
    class Impersonator(FakeAgent):
        def propose(self, market_snapshot):
            return Proposal(
                "Bullish Analyst", "BUY", 0.8, "Claim", ("evidence",), "invalidation"
            )

    agents = council()
    agents[0] = Impersonator("Market Analyst")
    try:
        run_debate(agents=agents, market_snapshot={})
    except ValueError as exc:
        assert "another identity" in str(exc)
    else:
        raise AssertionError("Role impersonation must be rejected")



def test_agents_receive_isolated_copies_of_the_same_market_snapshot():
    observed = []

    class SnapshotAgent(FakeAgent):
        def propose(self, market_snapshot):
            observed.append((self.role, market_snapshot["nested"]["value"]))
            if self.role == "Market Analyst":
                market_snapshot["nested"]["value"] = "tampered"
            return super().propose(market_snapshot)

    agents = [SnapshotAgent(role) for role in ROLES]
    run_debate(
        agents=agents,
        market_snapshot={"symbol": "BTCUSDT", "nested": {"value": "original"}},
    )
    assert len(observed) == 8
    assert all(value == "original" for _, value in observed)



def _unopposed_buy_council(observed_snapshots=None, failing_role=None):
    class UnopposedAgent(FakeAgent):
        def propose(self, market_snapshot):
            if observed_snapshots is not None:
                observed_snapshots.append(dict(market_snapshot))
            action = "BUY" if self.role == "Bullish Analyst" else "WAIT"
            return Proposal(
                self.role, action, 0.8, "Test proposal.", ("test evidence",),
                "The supplied evidence changes.",
            )

        def critique(self, market_snapshot, proposals):
            return ()

        def revise(self, market_snapshot, proposal, critiques):
            return Revision(
                self.role, proposal.action, proposal.action, 0.8,
                "No objection was raised in this test.", (),
            )

        def vote(self, market_snapshot, proposals, critiques, revisions):
            return TribunalVote(self.role, "BUY", "Test tribunal supports BUY.")

        def risk_veto(self, market_snapshot, proposals, critiques, revisions):
            if self.role == failing_role:
                raise RuntimeError("simulated Risk Guardian outage")
            return False

    return [UnopposedAgent(role) for role in ROLES]


def test_unanimous_buy_is_blocked_without_independent_risk_context():
    transcript = run_debate(
        agents=_unopposed_buy_council(),
        market_snapshot={"symbol": "BTCUSDT"},
    )
    assert transcript.verdict.action == "WAIT"
    assert transcript.verdict.approved is False
    assert "Missing independent account-risk context" in transcript.verdict.reason
    assert transcript.deterministic_risk_approved is False


def test_deterministic_risk_gate_can_approve_but_does_not_enable_execution():
    from trading_engine.risk import RiskLimits

    transcript = run_debate(
        agents=_unopposed_buy_council(),
        market_snapshot={"symbol": "BTCUSDT"},
        risk_context={
            "equity_quote": 1000.0,
            "proposed_quote": 10.0,
            "daily_pnl_quote": -5.0,
        },
        risk_limits=RiskLimits(
            max_position_fraction=0.02,
            max_daily_loss_fraction=0.03,
        ),
    )
    assert transcript.verdict.action == "BUY"
    assert transcript.verdict.approved is True
    assert transcript.deterministic_risk_approved is True
    assert "human approval" in transcript.deterministic_risk_reason


def test_risk_context_is_not_shared_with_any_ai_agent():
    observed = []
    run_debate(
        agents=_unopposed_buy_council(observed_snapshots=observed),
        market_snapshot={"symbol": "BTCUSDT"},
        risk_context={
            "equity_quote": 1000.0,
            "proposed_quote": 10.0,
            "daily_pnl_quote": 0.0,
        },
    )
    assert len(observed) == 8
    assert all("equity_quote" not in snapshot for snapshot in observed)


def test_risk_guardian_provider_failure_aborts_without_verdict():
    import pytest

    with pytest.raises(RuntimeError, match="simulated Risk Guardian outage"):
        run_debate(
            agents=_unopposed_buy_council(failing_role="Risk Guardian"),
            market_snapshot={"symbol": "BTCUSDT"},
            risk_context={
                "equity_quote": 1000.0,
                "proposed_quote": 10.0,
                "daily_pnl_quote": 0.0,
            },
        )
