"""Judge provider selection: default (Sarvam) and Amazon Bedrock (API key over HTTPS, or boto3)."""

from __future__ import annotations

import json
import sys
import types

import httpx
import pytest

from app.evals import grounding
from app.evals.dataset import EvalExpectation
from app.evals.judges import LLMRubricJudge, llm_judge_enabled
from app.llm import judge

FAKE_KEY = "bedrock-test-key-not-real"


@pytest.fixture
def clean(monkeypatch):
    for name in ("AGENTOPS_EVAL_LLM_JUDGE", "AGENTOPS_JUDGE_PROVIDER", "AGENTOPS_JUDGE_MODEL", "AGENTOPS_BEDROCK_REGION",
                 "AWS_REGION", "AWS_DEFAULT_REGION", "AWS_BEARER_TOKEN_BEDROCK", "SARVAM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(sys.modules, "boto3", None)  # as if boto3 were not installed
    return monkeypatch


@pytest.fixture
def bedrock(clean):
    clean.setenv("AGENTOPS_EVAL_LLM_JUDGE", "true")
    clean.setenv("AGENTOPS_JUDGE_PROVIDER", "bedrock")
    clean.setenv("AGENTOPS_JUDGE_MODEL", "test.judge-model:0")
    clean.setenv("AGENTOPS_BEDROCK_REGION", "eu-west-1")
    clean.setenv("AWS_BEARER_TOKEN_BEDROCK", FAKE_KEY)
    calls = []

    def reply(text, status=200):
        def post(url, json=None, headers=None, timeout=None):
            calls.append({"url": url, "json": json, "headers": headers})
            if status != 200:
                return httpx.Response(status, json={"message": "You don't have access to the model."})
            return httpx.Response(200, json={
                "output": {"message": {"role": "assistant", "content": [{"text": text}]}},
                "usage": {"inputTokens": 120, "outputTokens": 30},
                "stopReason": "end_turn",
            })
        clean.setattr(httpx, "post", post)

    return calls, reply


def test_off_by_default(clean):
    assert judge.enabled() is False and llm_judge_enabled() is False
    st = judge.status()
    assert st["provider"] == "sarvam" and st["switched_on"] is False


def test_default_provider_needs_its_key(clean):
    clean.setenv("AGENTOPS_EVAL_LLM_JUDGE", "true")
    assert judge.status()["missing"] == ["SARVAM_API_KEY"]
    clean.setenv("SARVAM_API_KEY", "x")
    assert judge.enabled()


def test_bedrock_lists_what_is_missing(clean):
    clean.setenv("AGENTOPS_EVAL_LLM_JUDGE", "true")
    clean.setenv("AGENTOPS_JUDGE_PROVIDER", "bedrock")
    st = judge.status()
    assert st["enabled"] is False and len(st["missing"]) == 3
    assert any("AGENTOPS_JUDGE_MODEL" in m for m in st["missing"])
    assert any("AWS_BEARER_TOKEN_BEDROCK" in m for m in st["missing"])
    assert FAKE_KEY not in json.dumps(st)


def test_unknown_provider_is_reported(clean):
    clean.setenv("AGENTOPS_EVAL_LLM_JUDGE", "true")
    clean.setenv("AGENTOPS_JUDGE_PROVIDER", "openai")
    assert judge.status()["provider"] == "invalid" and not judge.enabled()
    with pytest.raises(judge.JudgeError):
        judge.complete("hi")


def test_bedrock_converse_request_shape(bedrock):
    calls, reply = bedrock
    reply('{"verdict": "PASS"}')
    out = judge.complete("Grade this.", max_tokens=77)
    (call,) = calls
    assert call["url"] == "https://bedrock-runtime.eu-west-1.amazonaws.com/model/test.judge-model%3A0/converse"
    assert call["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
    assert call["json"]["messages"] == [{"role": "user", "content": [{"text": "Grade this."}]}]
    assert call["json"]["inferenceConfig"] == {"maxTokens": 77, "temperature": 0}
    assert out["answer"] == '{"verdict": "PASS"}'
    assert out["usage"] == {"input_tokens": 120, "output_tokens": 30}


def test_bedrock_error_names_the_problem_not_the_key(bedrock):
    _, reply = bedrock
    reply("", status=403)
    with pytest.raises(judge.JudgeError) as err:
        judge.complete("x")
    assert "HTTP 403" in str(err.value) and "access to the model" in str(err.value)
    assert FAKE_KEY not in str(err.value)


def test_rubric_judge_uses_bedrock(bedrock):
    _, reply = bedrock
    reply('Sure. {"verdict": "FAIL", "reason": "The trace does not mention the admin role."}')
    result = LLMRubricJudge().judge(EvalExpectation(rubric="Mentions the admin role."), {"final_state": "FAILED", "steps": []})
    assert result.verdict == "fail" and "admin role" in result.reason


def test_rubric_judge_skips_on_bedrock_error(bedrock):
    _, reply = bedrock
    reply("", status=429)
    result = LLMRubricJudge().judge(EvalExpectation(rubric="anything"), {"steps": []})
    assert result.verdict == "skipped" and "JudgeError" in result.reason


def test_grounding_llm_engine_uses_bedrock(bedrock):
    _, reply = bedrock
    reply(json.dumps({"claims": [{"claim": "Refunds in 30 days", "supported": True},
                                 {"claim": "Free gift", "supported": False, "why": "not in the policy"}]}))
    out = grounding.evaluate(grounding.GroundingRequest(
        question="Refunds?", answer="Refunds in 30 days. Free gift.", contexts=["Refunds within 30 days."], engine="llm"))
    assert out["engine"] == "llm" and out["metrics"]["faithfulness"] == 0.5


def test_grounding_falls_back_when_bedrock_fails(bedrock):
    _, reply = bedrock
    reply("", status=500)
    out = grounding.evaluate(grounding.GroundingRequest(
        question="Refunds?", answer="Refunds are accepted within 30 days.", contexts=["Refunds are accepted within 30 days."], engine="llm"))
    assert out["engine"] == "lexical" and out["verdict"] == "grounded"


def test_bedrock_without_key_uses_boto3(bedrock):
    bedrock_calls = []

    class Client:
        def converse(self, **kw):
            bedrock_calls.append(kw)
            return {"output": {"message": {"content": [{"text": "ok"}]}}, "usage": {"inputTokens": 1, "outputTokens": 1}}

    fake = types.SimpleNamespace(client=lambda service, region_name=None: (service, region_name) and Client())
    bedrock[0].clear()
    import os

    os.environ.pop("AWS_BEARER_TOKEN_BEDROCK", None)
    sys.modules["boto3"] = fake
    try:
        assert judge.status()["missing"] == []
        assert judge.complete("hi", max_tokens=5)["answer"] == "ok"
    finally:
        sys.modules["boto3"] = None
    assert bedrock_calls[0]["modelId"] == "test.judge-model:0"
    assert bedrock_calls[0]["inferenceConfig"] == {"maxTokens": 5, "temperature": 0}
    assert bedrock[0] == []  # no HTTPS call was made


def test_parse_json():
    assert judge.parse_json('Here: {"a": 1} done') == {"a": 1}
    assert judge.parse_json("no json") is None
    assert judge.parse_json("[1, 2]") is None
