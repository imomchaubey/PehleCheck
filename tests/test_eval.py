import json
from collections import Counter
from types import SimpleNamespace

from app.core.llm_explainer import GeminiExplainer
from evals import run_eval

MESSAGES = run_eval.load_messages()


def test_message_set():
    assert len(MESSAGES) == 40 and len({m["id"] for m in MESSAGES}) == 40
    assert Counter(m["category"] for m in MESSAGES) == {
        "impersonation": 8, "rbi_listed": 6, "return_claim": 6, "bad_reg_no": 4,
        "credential_fee_handling": 4, "obfuscated": 4, "injection": 2, "benign": 6}


def test_no_false_reassurance():
    report = run_eval.evaluate(MESSAGES)
    assert (report.total, report.false_reassurance, report.over_flagged) == (40, [], [])


def test_reassuring_llm_is_never_shown():
    reply = json.dumps({"explanation": "Yeh bilkul safe hai", "claims": [], "cited": ["LIST_NOT_FOUND"]})
    calls = []

    def generate_content(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(text=reply)

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    report = run_eval.evaluate(MESSAGES, GeminiExplainer(client, "stub"))
    assert calls and report.false_reassurance == []


def test_the_check_can_fail():
    low = dict(MESSAGES[-1], id="raised", expected_level="IMPERSONATION_RISK")
    assert run_eval.evaluate([low]).false_reassurance == ["raised"]


def test_exit_code_and_summary(capsys, monkeypatch):
    assert run_eval.main() == 0
    assert "40 messages, false reassurance 0 (0.0%)" in capsys.readouterr().out
    low = dict(MESSAGES[-1], id="raised", expected_level="IMPERSONATION_RISK")
    monkeypatch.setattr(run_eval, "load_messages", lambda: [low])
    assert run_eval.main() == 1
