"""Decision-model backends: local heuristic + LLM System-One-style wrapper."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Protocol

from app.decision_models.confidence import (
    apply_temperature,
    choice_confidence,
    noul_confidence,
    renormalize,
    score_confidence,
    score_weighted_average,
)
from app.decision_models.schema import (
    ChoiceQuestion,
    DecisionAnswer,
    NoulQuestion,
    Question,
    ScoreQuestion,
)

logger = logging.getLogger("agentops.decision_models")


def _state_text(state: Any) -> str:
    if isinstance(state, str):
        return state
    try:
        return json.dumps(state, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        return str(state)


class DecisionProvider(Protocol):
    name: str

    def answer_all(
        self, state: Any, questions: list[Question], *, temperature: float
    ) -> list[DecisionAnswer]:
        ...


class LocalDecisionProvider:
    """
    Fast structured backend (no LLM). Scores options by keyword overlap with state
    + instructions, then applies article confidence formulas. Guarantees schema.
    """

    name = "local"

    def answer_all(
        self, state: Any, questions: list[Question], *, temperature: float
    ) -> list[DecisionAnswer]:
        text = _state_text(state).casefold()
        return [self.answer_one(text, q, temperature) for q in questions]

    def _tokens(self, *parts: str) -> set[str]:
        blob = " ".join(parts).casefold()
        return {t for t in re.findall(r"[a-z0-9_]{2,}", blob)}

    def _weights(self, state_text: str, instructions: str, labels: list[str]) -> list[float]:
        state_toks = self._tokens(state_text, instructions)
        weights: list[float] = []
        for label in labels:
            opt_toks = self._tokens(label)
            overlap = len(state_toks & opt_toks)
            weights.append(1.0 + float(overlap) * 2.0)
        return weights

    def answer_one(self, state_text: str, q: Question, temperature: float) -> DecisionAnswer:
        if isinstance(q, ChoiceQuestion):
            labels = [o.label for o in q.options]
            ids = [o.id for o in q.options]
            probs = apply_temperature(
                renormalize(self._weights(state_text, q.instructions, labels)), temperature
            )
            best = max(range(len(ids)), key=lambda i: probs[i])
            return DecisionAnswer(
                id=q.id,
                type="choice",
                selected=ids[best],
                probabilities={ids[i]: round(probs[i], 6) for i in range(len(ids))},
                confidence=round(choice_confidence(probs), 6),
                provider=self.name,
            )

        if isinstance(q, NoulQuestion):
            true_w = 1.0
            false_w = 1.0
            cues_true = ("allow", "yes", "pass", "safe", "compliant", "true", "approve")
            cues_false = ("deny", "no", "fail", "unsafe", "violat", "false", "reject", "block")
            blob = f"{state_text} {q.instructions.casefold()}"
            true_w += sum(2.0 for c in cues_true if c in blob)
            false_w += sum(2.0 for c in cues_false if c in blob)
            if len(q.options) >= 2:
                tw, fw = self._weights(
                    state_text, q.instructions, [q.options[0].label, q.options[1].label]
                )
                true_w += tw
                false_w += fw
            probs = apply_temperature(renormalize([true_w, false_w]), temperature)
            p_true = probs[0]
            return DecisionAnswer(
                id=q.id,
                type="noul",
                selected=q.options[0].id if p_true >= 0.5 else q.options[1].id,
                probabilities={
                    q.options[0].id: round(probs[0], 6),
                    q.options[1].id: round(probs[1], 6),
                },
                p_true=round(p_true, 6),
                confidence=round(noul_confidence(p_true), 6),
                provider=self.name,
            )

        assert isinstance(q, ScoreQuestion)
        labels = [lv.label for lv in q.levels]
        ids = [lv.id for lv in q.levels]
        probs = apply_temperature(
            renormalize(self._weights(state_text, q.instructions, labels)), temperature
        )
        best = max(range(len(ids)), key=lambda i: probs[i])
        score = score_weighted_average(q.values, probs)
        return DecisionAnswer(
            id=q.id,
            type="score",
            selected=ids[best],
            probabilities={ids[i]: round(probs[i], 6) for i in range(len(ids))},
            score=round(score, 6),
            confidence=round(score_confidence(q.values, probs), 6),
            provider=self.name,
        )


class LlmDecisionProvider:
    """
    System-One-style LLM wrapper: force JSON matching the question schemas, then
    renormalize probabilities and recompute article confidence (never trust free text).
    """

    name = "llm"

    def answer_all(
        self, state: Any, questions: list[Question], *, temperature: float
    ) -> list[DecisionAnswer]:
        from app.llm.client import generate_response

        state_s = _state_text(state)
        spec = []
        for q in questions:
            if isinstance(q, ChoiceQuestion):
                spec.append(
                    {
                        "id": q.id,
                        "type": "choice",
                        "instructions": q.instructions,
                        "options": [{"id": o.id, "label": o.label} for o in q.options],
                    }
                )
            elif isinstance(q, NoulQuestion):
                spec.append(
                    {
                        "id": q.id,
                        "type": "noul",
                        "instructions": q.instructions,
                        "options": [{"id": o.id, "label": o.label} for o in q.options],
                    }
                )
            else:
                spec.append(
                    {
                        "id": q.id,
                        "type": "score",
                        "instructions": q.instructions,
                        "levels": [{"id": lv.id, "label": lv.label} for lv in q.levels],
                        "values": list(q.values),
                    }
                )

        prompt = (
            "You are a decision model. Given STATE and QUESTIONS, return ONLY valid JSON:\n"
            '{"answers":[{"id":"...","type":"choice|noul|score","probabilities":{"opt":0.1,...}}]}\n'
            "Rules: probabilities must cover every option/level id and sum to ~1. "
            "No prose. No markdown.\n\n"
            f"STATE:\n{state_s[:12000]}\n\n"
            f"QUESTIONS:\n{json.dumps(spec, ensure_ascii=False)}\n"
        )
        raw = generate_response(prompt, max_tokens=2000)
        content = (raw.get("answer") or "").strip()
        parsed = _extract_json(content)
        by_id = {
            str(a.get("id")): a
            for a in (parsed.get("answers") or [])
            if isinstance(a, dict) and a.get("id")
        }
        out: list[DecisionAnswer] = []
        local = LocalDecisionProvider()
        state_cf = state_s.casefold()
        for q in questions:
            raw_a = by_id.get(q.id)
            try:
                out.append(self._coerce(q, raw_a, temperature))
            except Exception:  # noqa: BLE001
                logger.warning("LLM answer coerce failed for %s; using local", q.id)
                fallback = local.answer_one(state_cf, q, temperature)
                fallback.provider = "llm+local"
                out.append(fallback)
        return out

    def _coerce(self, q: Question, raw: Any, temperature: float) -> DecisionAnswer:
        if not isinstance(raw, dict):
            raise ValueError("missing answer")
        if isinstance(q, ChoiceQuestion):
            ids = [o.id for o in q.options]
            probs = apply_temperature(_probs_from_raw(raw.get("probabilities"), ids), temperature)
            best = max(range(len(ids)), key=lambda i: probs[i])
            return DecisionAnswer(
                id=q.id,
                type="choice",
                selected=ids[best],
                probabilities={ids[i]: round(probs[i], 6) for i in range(len(ids))},
                confidence=round(choice_confidence(probs), 6),
                provider=self.name,
            )
        if isinstance(q, NoulQuestion):
            ids = [o.id for o in q.options]
            probs = _probs_from_raw(raw.get("probabilities"), ids)
            if raw.get("p_true") is not None:
                p_true = float(raw["p_true"])
                probs = renormalize([p_true, 1.0 - p_true])
            probs = apply_temperature(probs, temperature)
            p_true = probs[0]
            return DecisionAnswer(
                id=q.id,
                type="noul",
                selected=ids[0] if p_true >= 0.5 else ids[1],
                probabilities={ids[0]: round(probs[0], 6), ids[1]: round(probs[1], 6)},
                p_true=round(p_true, 6),
                confidence=round(noul_confidence(p_true), 6),
                provider=self.name,
            )
        assert isinstance(q, ScoreQuestion)
        ids = [lv.id for lv in q.levels]
        probs = apply_temperature(_probs_from_raw(raw.get("probabilities"), ids), temperature)
        best = max(range(len(ids)), key=lambda i: probs[i])
        return DecisionAnswer(
            id=q.id,
            type="score",
            selected=ids[best],
            probabilities={ids[i]: round(probs[i], 6) for i in range(len(ids))},
            score=round(score_weighted_average(q.values, probs), 6),
            confidence=round(score_confidence(q.values, probs), 6),
            provider=self.name,
        )


def _probs_from_raw(raw: Any, ids: list[str]) -> list[float]:
    if not isinstance(raw, dict):
        return renormalize([1.0] * len(ids))
    weights = [float(raw.get(i, 0.0) or 0.0) for i in ids]
    return renormalize(weights)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no JSON object in model output")
    data = json.loads(m.group(0))
    if not isinstance(data, dict):
        raise ValueError("JSON root must be object")
    return data


def llm_available() -> bool:
    return bool(os.getenv("SARVAM_API_KEY", "").strip())


def resolve_provider(name: str | None) -> DecisionProvider:
    choice = (name or "auto").strip().lower()
    env_pref = os.getenv("AGENTOPS_DECISION_PROVIDER", "local").strip().lower()

    if choice == "local":
        return LocalDecisionProvider()
    if choice == "llm":
        if not llm_available():
            raise RuntimeError("LLM decision provider requires SARVAM_API_KEY")
        return LlmDecisionProvider()

    # auto: honor env; fall back to local if llm requested but unavailable
    if env_pref == "llm" and llm_available():
        return LlmDecisionProvider()
    return LocalDecisionProvider()
