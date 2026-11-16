"""Chọn KOL (Linh/Minh) dẫn video cho một sản phẩm."""
from __future__ import annotations

from pydantic import BaseModel

from affvid.costs import CostLedger
from affvid.models import CostEntry, Product
from affvid.persona import Persona
from affvid.script_writer import MODEL, PRICES


class KolChoice(BaseModel):
    fit: list[str]


def _prompt(product: Product, personas: list[Persona]) -> str:
    kols = "\n".join(f"- id \"{p.id}\" ({p.name}): {', '.join(p.categories)}" for p in personas)
    hl = "; ".join(product.highlights)
    return (f"Sản phẩm: {product.name}\nĐiểm nổi bật: {hl}\n\nCác KOL và mảng sản phẩm của họ:\n{kols}\n\n"
            "Trả về danh sách id các KOL có mảng phù hợp với sản phẩm này (có thể nhiều người).")


def pick_kol(product: Product, personas: list[Persona], client, ledger: CostLedger, run_id: str,
             recent_counts: dict[str, int]) -> Persona:
    resp = client.beta.messages.parse(
        model=MODEL, max_tokens=1000, messages=[{"role": "user", "content": _prompt(product, personas)}],
        output_format=KolChoice, output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    )
    pin, pout = PRICES.get(resp.model, PRICES[MODEL])
    ledger.add(CostEntry(run_id=run_id, item="kol_pick", provider="anthropic",
                         units=resp.usage.input_tokens + resp.usage.output_tokens, unit="tokens",
                         usd=resp.usage.input_tokens * pin / 1e6 + resp.usage.output_tokens * pout / 1e6))
    ids = {p.id for p in personas}
    fit = [i for i in (resp.parsed_output.fit if resp.parsed_output else []) if i in ids]
    candidates = [p for p in personas if p.id in fit] or list(personas)
    # Ít video gần đây nhất được ưu tiên; bằng nhau thì theo id.
    return min(candidates, key=lambda p: (recent_counts.get(p.id, 0), p.id))
