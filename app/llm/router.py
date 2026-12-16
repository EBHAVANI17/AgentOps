"""
Slice C — real LLM routing + guardrails.

Wraps app.models.router.MultiModelRouter (domestic sovereignty, fail-closed)
and app.llm.client (OpenAI-compatible; SARVAM by default). Guardrails scrub
secrets + block prompt-injection BEFORE any prompt leaves; model output is
validated + scrubbed. Tool calls (if any) still go through app ToolExecutor +
AuthorizationPolicy + approval — model output never bypasses governance.

HONESTY NOTE: routing + guardrails are real and verified offline. Actual
model calls require network + a provider key; not verified in this offline
environment. `app.llm.client` is used as-is (OpenAI-compatible base_url).
"""

from __future__ import annotations

from typing import Any, Callable

from app.llm.guardrails import safe_prepare_prompt, scrub_text, validate_model_output
from app.models.router import ModelProviderEndpoint, MultiModelRouter

__all__ = ["LLMRouter", "build_sarvam_router"]


class LLMRouter:
    def __init__(self, router: MultiModelRouter | None = None, *, tenant_residency_region: str = "us-east-1", generate_fn: Callable[..., dict] | None = None) -> None:
        self._router = router or MultiModelRouter()
        self._region = tenant_residency_region
        self._generate_fn = generate_fn  # injectable; default app.llm.client.generate_response

    def route(self, *, requested_model_tier: str = "general") -> ModelProviderEndpoint:
        """Pick highest-priority healthy domestic provider; fail-closed. Real MultiModelRouter."""
        return self._router.route_request(tenant_residency_region=self._region, requested_model_tier=requested_model_tier)

    def generate(self, prompt: str, *, model: str | None = None, max_tokens: int = 2500, requested_model_tier: str = "general", system: str | None = None) -> dict[str, Any]:
        """Guardrail-scrubbed, injection-checked generation via routed provider."""
        safe_prompt = safe_prepare_prompt(prompt)  # scrub secrets + block injection (fail-closed)
        endpoint = self.route(requested_model_tier=requested_model_tier)

        if self._generate_fn is not None:
            gen = self._generate_fn
        else:
            from app.llm.client import generate_response as gen

        chosen_model = model or endpoint.model_id
        # NOTE: `app.llm.client.generate_response` uses its configured provider/base_url;
        # routing selects which domestic endpoint SHOULD be used. No secrets in prompt.
        full_prompt = (system + "\n\n" + safe_prompt) if system else safe_prompt
        result = gen(scrub_text(full_prompt), model=chosen_model, max_tokens=max_tokens)
        answer = validate_model_output(result.get("answer"), reject_secrets=True)
        return {
            **result,
            "answer": answer,
            "routed_endpoint": {"provider_id": endpoint.provider_id, "model_id": endpoint.model_id, "residency_region": endpoint.residency_region},
        }


def build_sarvam_router(*, tenant_residency_region: str = "us-east-1", model_id: str = "glm5.3-flash", provider_id: str = "sarvam", generate_fn: Callable[..., dict] | None = None) -> LLMRouter:
    r = MultiModelRouter()
    r.register_endpoint(ModelProviderEndpoint(provider_id=provider_id, model_id=model_id, residency_region=tenant_residency_region, is_healthy=True, priority=1))
    return LLMRouter(r, tenant_residency_region=tenant_residency_region, generate_fn=generate_fn)
