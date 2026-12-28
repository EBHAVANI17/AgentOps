"""Answer grounding: is an agent's answer backed by the sources it was given?

The same ideas as Ragas / DeepEval RAG metrics, computed so they can run before every answer:

  faithfulness       share of the answer's claims (sentences) supported by the contexts
  answer_relevancy   how much of the question the answer addresses
  context_precision  were the relevant contexts ranked first (average precision)
  context_recall     share of the reference answer supported by the contexts (needs `reference`)

Engines:
  lexical (default)  deterministic and free: word overlap, and every number in a claim (amounts,
                     dates, account numbers) must appear in the sources. Approximate: it catches
                     invented figures and unsupported sentences, not subtle paraphrase errors.
  llm                faithfulness judged by the configured LLM (AGENTOPS_EVAL_LLM_JUDGE=true and a
                     provider key, as for the eval loop's rubric judge). The other metrics stay
                     lexical. Falls back to lexical if the LLM call fails.

Nothing is stored.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional, Sequence

from pydantic import BaseModel, Field, field_validator

logger = logging.getLogger("agentops.evals.grounding")

DEFAULT_THRESHOLD = 0.8
SUPPORT_OVERLAP = 0.6
RELEVANT_OVERLAP = 0.3
MIN_CLAIM_WORDS = 3

_STOP = frozenset(
    "a an the and or but if then else of to in on at by for with from as is are was were be been being "
    "this that these those it its it's we you your our they them their he she his her i me my "
    "do does did done have has had having will would can could should may might must shall not no yes "
    "so than too very just also about into over under again more most some any each other such only own "
    "same what which who whom whose when where why how all both few here there up down out off".split()
)
_WORD = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")
_SENT = re.compile(r"(?<=[.!?])\s+|\n+")


class GroundingRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(min_length=1, max_length=8000)
    contexts: list[str] = Field(default_factory=list, max_length=20)
    reference: str = Field(default="", max_length=8000)
    threshold: float = Field(default=DEFAULT_THRESHOLD, ge=0, le=1)
    engine: str = Field(default="lexical", pattern=r"^(lexical|llm)$")

    @field_validator("contexts")
    @classmethod
    def _ctx(cls, value: list[str]) -> list[str]:
        if any(len(c) > 8000 for c in value):
            raise ValueError("Each context can be at most 8,000 characters.")
        return value


def _norm_number(tok: str) -> str:
    return tok.replace(",", "")


def _tokens(text: str) -> list[str]:
    return [_norm_number(t) for t in _WORD.findall(text.lower())]


def _stem(word: str) -> str:
    """Light suffix stripping so "refunds" matches "refund" and "approved" matches "approve"."""
    if any(c.isdigit() for c in word):
        return word
    for suffix in ("ies", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def _content(text: str) -> set[str]:
    return {_stem(t) for t in _tokens(text) if t not in _STOP and (len(t) > 2 or any(c.isdigit() for c in t))}


def _numbers(text: str) -> set[str]:
    return {t.rstrip(".") for t in _tokens(text) if any(c.isdigit() for c in t)}


def claims(answer: str) -> list[str]:
    parts = [p.strip(" -•*\t") for p in _SENT.split(answer or "")]
    return [p for p in parts if len(_content(p)) >= MIN_CLAIM_WORDS or (_numbers(p) and len(_content(p)) >= 1)]


def _support(claim: str, ctx_sets: Sequence[set[str]], ctx_numbers: set[str]) -> tuple[bool, str]:
    words = _content(claim)
    missing_numbers = sorted(_numbers(claim) - ctx_numbers)
    if missing_numbers:
        return False, f"{', '.join(missing_numbers[:3])} not in the sources"
    best = max((len(words & c) / len(words) for c in ctx_sets), default=0.0) if words else 1.0
    if best >= SUPPORT_OVERLAP:
        return True, ""
    return False, "not found in the sources"


def _faithfulness_lexical(answer: str, contexts: Sequence[str]) -> tuple[float, list[dict[str, Any]], int]:
    ctx_sets = [_content(c) for c in contexts]
    ctx_numbers = set().union(*(_numbers(c) for c in contexts)) if contexts else set()
    found = claims(answer)
    unsupported = []
    for c in found:
        ok, why = _support(c, ctx_sets, ctx_numbers)
        if not ok:
            unsupported.append({"claim": c[:300], "why": why})
    score = 1.0 if not found else (len(found) - len(unsupported)) / len(found)
    return score, unsupported, len(found)


def _faithfulness_llm(answer: str, contexts: Sequence[str]) -> Optional[tuple[float, list[dict[str, Any]], int]]:
    from app.evals.judges import llm_judge_enabled

    if not llm_judge_enabled():
        return None
    prompt = (
        "Split the ANSWER into factual claims and say whether the SOURCES support each one.\n"
        f"SOURCES:\n{json.dumps(list(contexts))[:12000]}\n"
        f"ANSWER:\n{answer[:6000]}\n"
        'Reply with ONLY JSON: {"claims": [{"claim": "...", "supported": true|false, "why": "<short>"}]}'
    )
    try:
        from app.llm.client import generate_response

        raw = generate_response(prompt, max_tokens=800)["answer"] or ""
        parsed = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
        items = [c for c in parsed.get("claims", []) if isinstance(c, dict) and c.get("claim")]
        if not items:
            return None
        bad = [{"claim": str(c["claim"])[:300], "why": str(c.get("why") or "not supported")[:200]}
               for c in items if not c.get("supported")]
        return (len(items) - len(bad)) / len(items), bad, len(items)
    except Exception:  # noqa: BLE001 — provider, parsing: fall back to lexical
        logger.warning("LLM grounding judge failed; using lexical", exc_info=True)
        return None


def answer_relevancy(question: str, answer: str) -> float:
    q = _content(question)
    if not q:
        return 1.0
    return round(len(q & _content(answer)) / len(q), 3)


def context_precision(question: str, contexts: Sequence[str], reference: str = "") -> Optional[float]:
    if not contexts:
        return None
    target = _content(question) | _content(reference)
    if not target:
        return None
    relevant = [len(_content(c) & target) / len(target) >= RELEVANT_OVERLAP for c in contexts]
    hits, precisions = 0, []
    for k, rel in enumerate(relevant, start=1):
        if rel:
            hits += 1
            precisions.append(hits / k)
    return round(sum(precisions) / len(precisions), 3) if precisions else 0.0


def context_recall(reference: str, contexts: Sequence[str]) -> Optional[float]:
    if not reference.strip():
        return None
    score, _, _ = _faithfulness_lexical(reference, contexts)
    return round(score, 3)


def evaluate(req: GroundingRequest) -> dict[str, Any]:
    engine = "lexical"
    result = None
    if req.engine == "llm":
        result = _faithfulness_llm(req.answer, req.contexts)
        if result is not None:
            engine = "llm"
    if result is None:
        result = _faithfulness_lexical(req.answer, req.contexts)
    faith, unsupported, n_claims = result
    invented_numbers = any("not in the sources" in u["why"] and u["why"][0].isdigit() for u in unsupported)
    grounded = bool(req.contexts) and faith >= req.threshold and not invented_numbers
    if not req.contexts:
        reason = "No sources were given, so nothing in the answer can be checked."
    elif grounded:
        reason = f"{round(faith * 100)}% of the answer's claims are in the sources."
    elif invented_numbers:
        reason = "The answer has figures that are not in the sources."
    else:
        reason = f"Only {round(faith * 100)}% of the answer's claims are backed by the sources."
    return {
        "verdict": "grounded" if grounded else "ungrounded",
        "reason": reason,
        "engine": engine,
        "metrics": {
            "faithfulness": round(faith, 3),
            "answer_relevancy": answer_relevancy(req.question, req.answer),
            "context_precision": context_precision(req.question, req.contexts, req.reference),
            "context_recall": context_recall(req.reference, req.contexts),
        },
        "claims": n_claims,
        "unsupported": unsupported[:20],
        "threshold": req.threshold,
    }


# ----------------------------------------------------------------------
# Golden sets: run many, and export for Ragas / DeepEval / Promptfoo
# ----------------------------------------------------------------------
class GoldenRow(BaseModel):
    id: str = Field(default="", max_length=64)
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(default="", max_length=8000)
    contexts: list[str] = Field(default_factory=list, max_length=20)
    reference: str = Field(default="", max_length=8000)


class GoldenSet(BaseModel):
    rows: list[GoldenRow] = Field(min_length=1, max_length=200)
    threshold: float = Field(default=DEFAULT_THRESHOLD, ge=0, le=1)
    engine: str = Field(default="lexical", pattern=r"^(lexical|llm)$")


def run_set(golden: GoldenSet) -> dict[str, Any]:
    results = []
    for i, row in enumerate(golden.rows):
        rid = row.id or f"q{i + 1}"
        if not row.answer.strip():
            results.append({"id": rid, "verdict": "skipped", "reason": "No answer to check."})
            continue
        out = evaluate(GroundingRequest(question=row.question, answer=row.answer, contexts=row.contexts,
                                        reference=row.reference, threshold=golden.threshold, engine=golden.engine))
        results.append({"id": rid, **out})
    scored = [r for r in results if r["verdict"] != "skipped"]

    def mean(name: str) -> Optional[float]:
        vals = [r["metrics"][name] for r in scored if r["metrics"][name] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    return {
        "rows": len(results),
        "scored": len(scored),
        "grounded": sum(r["verdict"] == "grounded" for r in scored),
        "averages": {m: mean(m) for m in ("faithfulness", "answer_relevancy", "context_precision", "context_recall")},
        "results": results,
    }


def export(golden: GoldenSet, fmt: str) -> Any:
    """The golden set in another tool's format, so the same questions run there too."""
    rows = golden.rows
    if fmt == "ragas":
        # ragas EvaluationDataset.from_list(...) / SingleTurnSample fields
        return [{"user_input": r.question, "response": r.answer, "retrieved_contexts": r.contexts,
                 **({"reference": r.reference} if r.reference else {})} for r in rows]
    if fmt == "deepeval":
        # deepeval LLMTestCase fields
        return [{"input": r.question, "actual_output": r.answer, "retrieval_context": r.contexts,
                 **({"expected_output": r.reference} if r.reference else {})} for r in rows]
    if fmt == "promptfoo":
        # promptfooconfig "tests": vars plus model-graded RAG assertions
        threshold = golden.threshold
        return {
            "description": "AgentOps golden set",
            "tests": [
                {
                    "description": r.id or r.question[:60],
                    "vars": {"query": r.question, "context": "\n\n".join(r.contexts), "answer": r.answer},
                    "assert": [
                        {"type": "context-faithfulness", "threshold": threshold},
                        {"type": "answer-relevance", "threshold": 0.7},
                        {"type": "context-relevance", "threshold": 0.7},
                    ],
                }
                for r in rows
            ],
        }
    raise ValueError("format must be ragas, deepeval or promptfoo")
