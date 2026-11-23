"""Lớp trung gian để kịch bản và chọn KOL gọi được Gemini thay cho Claude.

GeminiClient có cùng dạng `client.beta.messages.parse(...)` mà script_writer và kol_picker đang dùng,
nên hai module đó không cần biết nhà cung cấp là ai.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Callable

from google import genai
from google.genai import types

GEMINI_PRICES = {  # USD / 1M token (input, output), gói trả phí, văn bản. Nguồn: aistudio.google.com/docs/pricing
    "gemini-3.8-flash": (0.75, 3.75),
}


def _text_of(system: Any) -> str:
    if isinstance(system, str):
        return system
    return "\n\n".join(b.get("text", "") for b in (system or []) if isinstance(b, dict))


def _contents(messages: list[dict]) -> list[types.Content]:
    out = []
    for m in messages:
        role = "model" if m["role"] == "assistant" else "user"
        out.append(types.Content(role=role, parts=[types.Part(text=str(m["content"]))]))
    return out


class _Messages:
    def __init__(self, generate: Callable[..., Any], model: str):
        self._generate, self._model = generate, model

    def parse(self, *, model: str = "", max_tokens: int = 4000, system: Any = None, messages: list[dict],
              output_format: type, output_config: dict | None = None, betas=None, fallbacks=None, **_: Any):
        # model, output_config (effort), betas và fallbacks là tham số riêng của Claude, bỏ qua ở đây.
        config = types.GenerateContentConfig(
            system_instruction=_text_of(system) or None,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_schema=output_format,
        )
        resp = self._generate(model=self._model, contents=_contents(messages), config=config)
        usage = resp.usage_metadata
        finish = str(getattr(resp.candidates[0], "finish_reason", "") or "") if resp.candidates else ""
        return SimpleNamespace(
            parsed_output=resp.parsed,
            stop_reason="refusal" if "SAFETY" in finish or "PROHIBITED" in finish else "end_turn",
            model=self._model,
            usage=SimpleNamespace(
                input_tokens=int(usage.prompt_token_count or 0),
                output_tokens=int((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))),
        )


class GeminiClient:
    def __init__(self, api_key: str, model: str, generate: Callable[..., Any] | None = None):
        # Giữ tham chiếu tới genai.Client: nếu chỉ giữ hàm bound thì client bị hủy và kết nối HTTP bị đóng.
        self._client = None
        if generate is None:
            self._client = genai.Client(api_key=api_key)
            generate = self._client.models.generate_content
        self.beta = SimpleNamespace(messages=_Messages(generate, model))
