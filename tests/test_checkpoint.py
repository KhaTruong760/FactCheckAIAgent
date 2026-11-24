import threading
import typing

import pytest
from pydantic import BaseModel

from graph import builder
from graph.builder import build_graph
from graph.checkpoint import STATE_TYPES, sqlite_checkpointer
from graph.state import FactCheckState, ResearchTask

INPUT = {"run_id": "r1", "topic": "the Eiffel Tower"}
CONFIG = {"configurable": {"thread_id": "r1"}}


def _models_in(tp) -> set[str]:
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        return {tp.__name__}
    return set().union(*(_models_in(arg) for arg in typing.get_args(tp)))


def test_every_model_in_state_may_be_loaded_from_a_checkpoint():
    hints = {**typing.get_type_hints(FactCheckState), **typing.get_type_hints(ResearchTask)}
    assert set().union(*(_models_in(tp) for tp in hints.values())) <= set(STATE_TYPES)


def test_run_killed_mid_research_resumes_without_redoing_finished_work(tmp_path):
    calls, kill, q1_done = [], {"on": True}, threading.Event()

    def research(task):
        # branches run on parallel threads: kill q2 only once q1 has finished
        calls.append(task["sub_question"].id)
        if task["sub_question"].id == "q2" and kill["on"]:
            q1_done.wait(timeout=5)
            raise KeyboardInterrupt
        out = builder.research(task)
        if task["sub_question"].id == "q1":
            q1_done.set()
        return out

    db = tmp_path / "checkpoints.sqlite"
    with sqlite_checkpointer(db) as cp, pytest.raises(KeyboardInterrupt):
        build_graph({"research": research}, checkpointer=cp).invoke(INPUT, CONFIG)

    kill["on"] = False
    with sqlite_checkpointer(db) as cp:  # a fresh process would reopen the file like this
        graph = build_graph({"research": research}, checkpointer=cp)
        assert graph.get_state(CONFIG).next == ("research",)
        out = graph.invoke(None, CONFIG)

    assert sorted(calls) == ["q1", "q2", "q2"]  # q1 finished before the kill and isn't run again
    assert sorted(out["report"].claim_ids) == ["q1-r0-c1", "q2-r0-c1"]
    assert out["usage"].input_tokens == 6  # same total as an uninterrupted run
