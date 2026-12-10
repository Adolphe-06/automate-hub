from trading_engine.agents.debate import (
    Critique, Proposal, Revision, TribunalVote, resolve_debate,
)


def vote(judge: str, action: str, risks: tuple[str, ...] = ()) -> TribunalVote:
    return TribunalVote(judge, action, f"{judge} supports {action}", risks)


def empty_inputs():
    return {"proposals": [], "critiques": [], "revisions": []}


def test_three_distinct_judges_can_approve_strict_majority():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "BUY"), vote("judge-c", "WAIT")],
        risk_veto=False,
    )
    assert result.action == "BUY"
    assert result.approved is True


def test_duplicate_judge_cannot_manufacture_majority():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-a", "BUY"), vote("judge-b", "WAIT")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False
    assert "distinct" in result.reason


def test_two_judges_are_not_enough():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "BUY")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False


def test_risk_guardian_veto_overrides_unanimous_buy():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "BUY"), vote("judge-c", "BUY")],
        risk_veto=True,
    )
    assert result.action == "WAIT"
    assert result.approved is False


def test_unresolved_critical_objection_blocks_trade():
    critique = Critique(
        critic="Devil's Advocate",
        target="Bullish Analyst",
        objection="The price feed contains a gap.",
        evidence=("missing candle",),
        severity="critical",
    )
    result = resolve_debate(
        **{**empty_inputs(), "critiques": [critique]},
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "BUY"), vote("judge-c", "BUY")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False


def test_tie_defaults_to_wait():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "CLOSE"), vote("judge-c", "WAIT")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False


def test_wait_majority_is_not_a_trade_approval():
    result = resolve_debate(
        **empty_inputs(),
        tribunal_votes=[vote("judge-a", "WAIT"), vote("judge-b", "WAIT"), vote("judge-c", "BUY")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False


def test_proposal_requires_explicit_thesis_and_invalidation():
    try:
        Proposal("Bullish Analyst", "BUY", 0.8, " ", ("volume rising",), "trend breaks")
    except ValueError as exc:
        assert "explicit" in str(exc)
    else:
        raise AssertionError("Invalid proposal should be rejected")


def test_revision_and_critique_models_are_importable():
    assert Revision.__dataclass_fields__["unresolved_objections"].default == ()


def test_unresolved_agent_objection_blocks_trade():
    revision = Revision(
        "Bullish Analyst", "BUY", "BUY", 0.6,
        "I cannot resolve the concern about missing volume data.",
        ("Volume feed is incomplete.",),
    )
    result = resolve_debate(
        **{**empty_inputs(), "revisions": [revision]},
        tribunal_votes=[vote("judge-a", "BUY"), vote("judge-b", "BUY"), vote("judge-c", "BUY")],
        risk_veto=False,
    )
    assert result.action == "WAIT"
    assert result.approved is False
    assert "Volume feed is incomplete." in result.dissent


def test_proposal_rejects_boolean_and_nonfinite_confidence():
    import math
    for confidence in (True, False, math.nan, math.inf, -0.1, 1.1):
        try:
            Proposal("Bullish Analyst", "BUY", confidence, "thesis", (), "invalidation")
        except ValueError:
            pass
        else:
            raise AssertionError(f"Invalid confidence accepted: {confidence!r}")


def test_revision_rejects_boolean_confidence():
    try:
        Revision("Bullish Analyst", "BUY", "WAIT", True, "I considered the critique.", ())
    except ValueError as exc:
        assert "confidence" in str(exc)
    else:
        raise AssertionError("Boolean confidence must be rejected")


def test_vote_rejects_empty_rationale_and_invalid_action():
    for action, rationale in (("BUY", " "), ("SELL", "not an allowed action")):
        try:
            TribunalVote("Chief Judge", action, rationale)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid tribunal vote must be rejected")
