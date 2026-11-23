from types import SimpleNamespace

import pytest

from affvid.config import Settings
from affvid.costs import CostLedger
from affvid.llm import GeminiClient
from affvid.prototype import _claude_client
from affvid.script_writer import ScriptDraft, write_script


def _resp(parsed=None, finish="STOP", prompt=100, cand=50, thoughts=10):
    return SimpleNamespace(
        parsed=parsed,
        candidates=[SimpleNamespace(finish_reason=finish)],
        usage_metadata=SimpleNamespace(prompt_token_count=prompt, candidates_token_count=cand, thoughts_token_count=thoughts),
    )


GOOD = ScriptDraft(hook="Một trăm chín mươi chín nghìn mà xay ngon vậy đó mọi người",
                   body="Cối ba trăm tám mươi mi li lít, sạc USB, mang đi làm cực tiện.",
                   cta="Link ở bình luận nha mọi người", title_text="Máy xay mini 199k")


def test_translates_system_messages_and_schema():
    seen = {}

    def gen(**kw):
        seen.update(kw)
        return _resp(parsed=GOOD)
    c = GeminiClient("k", "gemini-3.8-flash", generate=gen)
    out = c.beta.messages.parse(model="claude-opus-5-5", max_tokens=1234,
                                system=[{"type": "text", "text": "A"}, {"type": "text", "text": "B"}],
                                messages=[{"role": "user", "content": "hỏi"}, {"role": "assistant", "content": "{}"}],
                                output_format=ScriptDraft, output_config={"effort": "medium"}, betas=["x"], fallbacks="default")
    assert seen["model"] == "gemini-3.8-flash"
    cfg = seen["config"]
    assert cfg.system_instruction == "A\n\nB"
    assert cfg.max_output_tokens == 1234 and cfg.response_mime_type == "application/json"
    assert cfg.response_schema is ScriptDraft
    assert [c.role for c in seen["contents"]] == ["user", "model"]
    assert out.parsed_output == GOOD and out.stop_reason == "end_turn" and out.model == "gemini-3.8-flash"


def test_usage_counts_thinking_as_output():
    c = GeminiClient("k", "gemini-3.8-flash", generate=lambda **kw: _resp(parsed=GOOD, prompt=100, cand=50, thoughts=10))
    out = c.beta.messages.parse(messages=[{"role": "user", "content": "x"}], output_format=ScriptDraft)
    assert (out.usage.input_tokens, out.usage.output_tokens) == (100, 60)


def test_safety_block_is_refusal():
    c = GeminiClient("k", "gemini-3.8-flash", generate=lambda **kw: _resp(parsed=None, finish="SAFETY"))
    out = c.beta.messages.parse(messages=[{"role": "user", "content": "x"}], output_format=ScriptDraft)
    assert out.stop_reason == "refusal" and out.parsed_output is None


def test_write_script_works_end_to_end_with_gemini(linh, demo_product, tmp_path):
    led = CostLedger(tmp_path / "c.jsonl")
    c = GeminiClient("k", "gemini-3.8-flash", generate=lambda **kw: _resp(parsed=GOOD))
    s = write_script(demo_product, "gia_soc", linh, c, led, "r1")
    assert s.hook == GOOD.hook and s.kol == "linh"
    [e] = led.entries()
    assert e.item == "script:linh" and e.usd == pytest.approx((100 * 0.75 + 60 * 3.75) / 1e6)


def test_provider_selection_and_missing_key():
    assert isinstance(_claude_client(Settings(_env_file=None, llm_provider="gemini", gemini_api_key="k")), GeminiClient)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        _claude_client(Settings(_env_file=None, llm_provider="gemini"))


def test_real_client_is_kept_alive(monkeypatch):
    import gc
    from affvid import llm as llm_mod
    created = []

    class FakeGenaiClient:
        def __init__(self, api_key):
            self.models = SimpleNamespace(generate_content=lambda **kw: _resp(parsed=GOOD))
            created.append(self)
    monkeypatch.setattr(llm_mod.genai, "Client", FakeGenaiClient)
    c = GeminiClient("k", "gemini-3.8-flash")
    gc.collect()
    assert c._client is created[0]
    out = c.beta.messages.parse(messages=[{"role": "user", "content": "x"}], output_format=ScriptDraft)
    assert out.parsed_output == GOOD
