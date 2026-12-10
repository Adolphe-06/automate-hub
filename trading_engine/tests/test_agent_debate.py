import pytest

from trading_engine.agents.debate import Critique, Proposal, TribunalVote, resolve_debate


def votes(actions=("BUY", "BUY", "WAIT")):
    return [TribunalVote(f"judge-{i}", action, f"Reason {i}") for i, action in enumerate(actions)]


def test_proposal_requires_valid_confidence_and_invalidation():
    with pytest.raises(ValueError):
        Proposal("Bullish Analyst", "BUY", 1.2, "Up", ("SMA",), "Break below support")


def test_agents_cannot_self_critique():
    with pytest.raises(ValueError):
        Critique("Quant Analyst", "Quant Analyst", "Weak sample", (), "high")


def test_strict_majority_can_reach_buy_verdict():
    result = resolve_debate(proposals=[], critiques=[], revisions=[], tribunal_votes=votes(), risk_veto=False)
    assert result.action == "BUY" and result.approved


def test_tie_defaults_to_wait():
    result = resolve_debate(proposals=[], critiques=[], revisions=[], tribunal_votes=votes(("BUY", "CLOSE", "WAIT", "BUY")), risk_veto=False)
    assert result.action == "WAIT" and not result.approved


def test_risk_guardian_veto_overrides_unanimous_buy():
    result = resolve_debate(proposals=[], critiques=[], revisions=[], tribunal_votes=votes(("BUY", "BUY", "BUY")), risk_veto=True)
    assert result.action == "WAIT" and "veto" in result.reason.lower()


def test_critical_objection_blocks_trade():
    critique = Critique("Devil's Advocate", "Bullish Analyst", "Data feed incomplete", ("missing candles",), "critical")
    result = resolve_debate(proposals=[], critiques=[critique], revisions=[], tribunal_votes=votes(), risk_veto=False)
    assert result.action == "WAIT" and not result.approved


def test_fewer_than_three_tribunal_votes_defaults_to_wait():
    result = resolve_debate(proposals=[], critiques=[], revisions=[], tribunal_votes=votes(("BUY", "BUY")), risk_veto=False)
    assert result.action == "WAIT"
