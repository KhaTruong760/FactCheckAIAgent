from datetime import datetime, timezone

import pytest

from agents.ground_check import ground_check, quote_matches
from graph.context import RunContext
from schemas import Claim, Evidence, Usage, Verdict

PAGE = ("The Eiffel Tower was completed in March 1889 as the entrance arch to the "
        "1889 World's Fair. It is 330 metres tall.")


class FakeRuntime:
    def __init__(self, context=None):
        self.context = context


def _evidence(eid="e1", text=PAGE):
    return Evidence(id=eid, url=f"https://example.com/{eid}", title=eid, published_at=None,
                    retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc), text=text, domain_score=0.5)


def _claim(cid, sq="q1"):
    return Claim(id=cid, text=f"Claim {cid}.", evidence_ids=["e1"], sub_question_id=sq)


def _verdict(cid, label="SUPPORTED", quote="completed in March 1889", evidence_id="e1"):
    return Verdict(claim_id=cid, label=label, confidence=0.9, quote=quote, evidence_id=evidence_id, reason="r")


def _state(verdicts, claims=None, round=0, cost=0.0):
    claims = claims or {v.claim_id: _claim(v.claim_id) for v in verdicts}
    return {
        "evidence": {"e1": _evidence()},
        "claims": claims,
        "verdicts": {v.claim_id: v for v in verdicts},
        "round": round,
        "usage": Usage(cost_usd=cost),
    }


def _run(state, **ctx):
    return ground_check(state, FakeRuntime(RunContext(**ctx)))


# --- quote matching ---

@pytest.mark.parametrize("quote", [
    "completed in March 1889",
    "  The Eiffel   Tower was\ncompleted in March 1889 ",  # whitespace
    "THE EIFFEL TOWER WAS COMPLETED",                       # case
    "the 1889 World’s Fair",                                 # curly apostrophe
    "It is 330 meters tall.",                                # one-letter typo
])
def test_quote_matches_despite_formatting(quote):
    assert quote_matches(quote, PAGE)


@pytest.mark.parametrize("quote", [
    "",
    "completed in June 1887",
    "The tower is painted bright red every spring.",
])
def test_quote_must_be_on_the_page(quote):
    assert not quote_matches(quote, PAGE)


LONG_PAGE = (PAGE + " Millions of people visit it every year, and most of them take the lift. "
             "The tower is repainted about every seven years to protect it from rust.")


@pytest.mark.parametrize("quote", [
    "The Eiffel Tower was completed in March 1889 [...] The tower is repainted about every seven years",
    "completed in March 1889 ... repainted about every seven years",
    "It is 330 metres tall. The tower is repainted about every seven years to protect it from rust.",  # unmarked gap
    "The tower is repainted about every seven years to protect it from rust.\nIt is 330 metres tall.",  # out of order
])
def test_a_quote_may_join_passages_that_are_all_on_the_page(quote):
    assert quote_matches(quote, LONG_PAGE)


@pytest.mark.parametrize("quote", [
    "The Eiffel Tower was completed in March 1889 [...] The tower was moved to Lyon in 1920.",
    "It is 330 metres tall. The tower was sold for scrap by its owners. Millions of people visit it every year",
    "The tower is repainted about every seven years [...] in rus",  # a short piece must be whole words
    "[...]",
])
def test_every_joined_passage_must_be_on_the_page(quote):
    assert not quote_matches(quote, LONG_PAGE)


# --- downgrades ---

def test_grounded_verdicts_are_left_alone():
    out = _run(_state([_verdict("c1")]))
    assert out == {"verdicts": {}, "revision_requests": []}


@pytest.mark.parametrize("label", ["SUPPORTED", "PARTIAL", "CONTRADICTED"])
def test_invented_quote_is_downgraded(label):
    v = _verdict("c1", label=label, quote="The tower was moved to Lyon in 1920.")
    out = _run(_state([v]), max_rounds=0)
    new = out["verdicts"]["c1"]
    assert new.label == "UNSUPPORTED"
    assert new.reason.startswith(f"Downgraded from {label}: quote not found on page e1")
    assert new.quote == v.quote  # kept for the trace


def test_quote_from_a_missing_page_is_downgraded():
    out = _run(_state([_verdict("c1", evidence_id="gone")]), max_rounds=0)
    assert out["verdicts"]["c1"].label == "UNSUPPORTED"
    assert "gone is not in the evidence" in out["verdicts"]["c1"].reason


def test_unsupported_verdicts_need_no_quote():
    out = _run(_state([_verdict("c1", label="UNSUPPORTED", quote="", evidence_id=None)]), max_rounds=0)
    assert out["verdicts"] == {}


# --- revision requests ---

def test_failing_claims_are_grouped_by_sub_question_and_tombstoned():
    claims = {"a": _claim("a", "q1"), "b": _claim("b", "q1"), "c": _claim("c", "q2"), "d": _claim("d", "q2")}
    verdicts = [_verdict("a", "UNSUPPORTED"), _verdict("b", "CONTRADICTED"), _verdict("c", "PARTIAL"),
                _verdict("d")]
    out = _run(_state(verdicts, claims))

    assert out["round"] == 1
    assert [(r.sub_question_id, r.claim_ids, r.round) for r in out["revision_requests"]] == [
        ("q1", ["a", "b"], 1), ("q2", ["c"], 1)]
    assert out["verdicts"] == {"a": None, "b": None, "c": None}


def test_downgraded_claims_count_as_failing():
    out = _run(_state([_verdict("c1", quote="made up")]))
    assert out["revision_requests"][0].claim_ids == ["c1"]
    assert out["verdicts"] == {"c1": None}


def test_few_failures_are_not_worth_a_round():
    # 1 of 5 failing is exactly the threshold, not over it
    verdicts = [_verdict(f"c{i}") for i in range(4)] + [_verdict("c4", "UNSUPPORTED")]
    out = _run(_state(verdicts))
    assert out["revision_requests"] == []
    assert "round" not in out


def test_no_revision_after_max_rounds():
    out = _run(_state([_verdict("c1", "UNSUPPORTED")], round=2), max_rounds=2)
    assert out == {"verdicts": {}, "revision_requests": []}


def test_no_revision_once_budget_is_spent():
    out = _run(_state([_verdict("c1", "UNSUPPORTED")], cost=1.0), max_cost_usd=1.0)
    assert out["revision_requests"] == []


def test_no_verdicts_means_nothing_to_revise():
    out = _run(_state([]))
    assert out == {"verdicts": {}, "revision_requests": []}
