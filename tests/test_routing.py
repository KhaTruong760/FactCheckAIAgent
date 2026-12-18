"""Every branch of every router. Routers only read state, so these are plain function calls."""
from langgraph.types import Send

from graph.builder import (
    MAX_WRITE_ATTEMPTS,
    route_after_audit,
    route_after_ground_check,
    route_after_plan,
    route_after_research,
)
from graph.context import RunContext
from schemas import RevisionRequest, SentenceVerdict, SubQuestion

SUB_QUESTIONS = [SubQuestion(id="q1", text="one"), SubQuestion(id="q2", text="two")]


def _sentence(label):
    return SentenceVerdict(sentence_index=0, text="s", label=label, evidence_id=None, quote="")


# --- route_after_plan ---

def test_plan_fans_out_one_round_zero_task_per_sub_question():
    sends = route_after_plan({"run_id": "r1", "sub_questions": SUB_QUESTIONS})
    assert all(isinstance(s, Send) and s.node == "research" for s in sends)
    assert [s.arg for s in sends] == [
        {"run_id": "r1", "round": 0, "sub_question": sq, "revision": None} for sq in SUB_QUESTIONS]


def test_plan_with_no_sub_questions_sends_nothing():
    assert route_after_plan({"run_id": "r1", "sub_questions": []}) == []


# --- route_after_research ---

class FakeRuntime:
    def __init__(self, context=None):
        self.context = context


def test_research_goes_to_critique_by_default():
    assert route_after_research({}, FakeRuntime()) == "critique"
    assert route_after_research({}, FakeRuntime(RunContext())) == "critique"


def test_research_skips_critique_without_critic():
    assert route_after_research({}, FakeRuntime(RunContext(critic=False))) == "write"


# --- route_after_ground_check ---

def test_no_revision_requests_goes_to_write():
    assert route_after_ground_check({"revision_requests": []}) == "write"


def test_revision_requests_resend_only_their_sub_questions():
    req = RevisionRequest(round=1, sub_question_id="q2", claim_ids=["c"], missing="m")
    sends = route_after_ground_check(
        {"run_id": "r1", "round": 1, "sub_questions": SUB_QUESTIONS, "revision_requests": [req]})
    assert [(s.node, s.arg) for s in sends] == [
        ("research", {"run_id": "r1", "round": 1, "sub_question": SUB_QUESTIONS[1], "revision": req})]


# --- route_after_audit ---

def test_clean_audit_finalizes():
    assert route_after_audit({"sentence_verdicts": [_sentence("SUPPORTED")], "write_attempts": 1}) == "finalize"


def test_empty_report_finalizes():
    assert route_after_audit({"sentence_verdicts": [], "write_attempts": 1}) == "finalize"


def test_unsupported_sentence_triggers_a_rewrite():
    state = {"sentence_verdicts": [_sentence("SUPPORTED"), _sentence("PARTIAL")], "write_attempts": 1}
    assert route_after_audit(state) == "write"


def test_rewrites_stop_at_max_attempts():
    state = {"sentence_verdicts": [_sentence("UNSUPPORTED")], "write_attempts": MAX_WRITE_ATTEMPTS}
    assert route_after_audit(state) == "finalize"
