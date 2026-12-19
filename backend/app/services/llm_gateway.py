"""Model-agnostic LLM gateway. Every LLM and evaluator call goes through here so token cost ($/ticket)
is captured centrally (PRD section 9, "Patterns to follow").

Providers (env LLM_PROVIDER):
  offline            deterministic, no network; the drafter/judges fall back to local heuristics.
                     Default for local dev, CI and the seeded demo.
  anthropic          Claude via the official Anthropic SDK (structured JSON output).
  openai_compatible  any OpenAI-compatible endpoint, e.g. a self-hosted vLLM server.

No managed Azure AI SDK is used anywhere (decision D-1).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def cost_usd(self) -> float:
        return (
            self.input_tokens * settings.price_input_per_mtok
            + self.output_tokens * settings.price_output_per_mtok
        ) / 1_000_000


@dataclass
class CostLedger:
    """Accumulates usage for one ticket run. Offline runs record an estimate (chars/4) so the
    $/ticket panel shows what the same run would cost on the configured model."""

    usage: Usage = field(default_factory=Usage)
    estimated: bool = False

    def add(self, input_tokens: int, output_tokens: int) -> None:
        self.usage.input_tokens += input_tokens
        self.usage.output_tokens += output_tokens

    def add_estimate(self, prompt: str, output: str) -> None:
        self.estimated = True
        self.add(len(prompt) // 4, len(output) // 4)

    @property
    def cost_usd(self) -> float:
        return round(self.usage.cost_usd, 6)


class LLMGatewayError(RuntimeError):
    pass


class LLMGateway:
    def __init__(self, provider: str | None = None, model: str | None = None) -> None:
        self.provider = provider or settings.llm_provider
        self.model = model or settings.llm_model
        self._anthropic: Any = None

    @property
    def offline(self) -> bool:
        return self.provider == "offline"

    def complete_json(
        self,
        *,
        system: str,
        prompt: str,
        schema: dict[str, Any],
        ledger: CostLedger,
        model: str | None = None,
        max_tokens: int = 16000,
    ) -> dict[str, Any]:
        """Return a JSON object that conforms to ``schema``."""
        if self.offline:
            raise LLMGatewayError("offline provider has no model; callers use local heuristics")
        if self.provider == "anthropic":
            return self._anthropic_json(system, prompt, schema, ledger, model or self.model, max_tokens)
        if self.provider == "openai_compatible":
            return self._openai_json(system, prompt, schema, ledger, model or self.model, max_tokens)
        raise LLMGatewayError(f"unknown LLM_PROVIDER {self.provider!r}")

    # --- Claude (official SDK) ---
    def _anthropic_json(
        self, system: str, prompt: str, schema: dict, ledger: CostLedger, model: str, max_tokens: int
    ) -> dict[str, Any]:
        import anthropic

        if self._anthropic is None:
            self._anthropic = anthropic.Anthropic()  # ANTHROPIC_API_KEY or `ant auth login` profile
        try:
            response = self._anthropic.beta.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                # Server-side refusal fallback, routed by refusal category.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.RateLimitError as exc:
            raise LLMGatewayError("rate limited by Claude API") from exc
        except anthropic.APIStatusError as exc:
            raise LLMGatewayError(f"Claude API error {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMGatewayError("could not reach Claude API") from exc
        ledger.add(response.usage.input_tokens, response.usage.output_tokens)
        if response.stop_reason == "refusal":
            raise LLMGatewayError("model declined the request")
        if response.stop_reason == "max_tokens":
            raise LLMGatewayError("model output truncated")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if text is None:
            raise LLMGatewayError("no text block in model response")
        return json.loads(text)

    # --- OpenAI-compatible (vLLM, etc.) ---
    def _openai_json(
        self, system: str, prompt: str, schema: dict, ledger: CostLedger, model: str, max_tokens: int
    ) -> dict[str, Any]:
        headers = {}
        if key := os.environ.get("OPENAI_COMPATIBLE_API_KEY"):
            headers["Authorization"] = f"Bearer {key}"
        body = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}},
        }
        try:
            r = httpx.post(
                f"{settings.openai_base_url}/chat/completions", json=body, headers=headers, timeout=120
            )
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMGatewayError(f"OpenAI-compatible endpoint error: {type(exc).__name__}") from exc
        data = r.json()
        usage = data.get("usage") or {}
        ledger.add(usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))
        return json.loads(data["choices"][0]["message"]["content"])


gateway = LLMGateway()
