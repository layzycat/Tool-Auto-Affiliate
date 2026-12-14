"""WIN Finder — tự động tìm sản phẩm WIN từ dữ liệu addlivetag.

Mục tiêu của Hà: tool tự tìm sản phẩm WIN với dữ liệu thay đổi/cập nhật
liên tục, không chọn tay vài sản phẩm mỗi sáng. Module này là phần logic
chấm điểm (giá trị cốt lõi); phần "quét" nặng (crawl toàn sàn, chống bot)
do addlivetag gánh — xem affvid.addlivetag. Thiết kế gốc:
workspace/proactivity/win-finder/win-finder-design.md; công thức v1 đã
kiểm chứng trên dữ liệu thật ngày 2026-12-11 (win_score.py).

Chấm điểm v1 (chuẩn hoá từng thành phần 0–1 trong cùng từ khoá):
- Lọc cứng: hoa hồng ≥ 5%, rating ≥ 4.5, giá 40k–500k (khoảng làm video
  được), daysTracked ≥ 8, sold30d > 0.
- 35% lượt bán 30 ngày (sold7d của nguồn hay null nên dùng sold30d),
  20% tăng trưởng growth (chặn trần 10 để sản phẩm mới không thổi điểm),
  20% tiền hoa hồng kỳ vọng mỗi đơn (giá × commissionRate),
  15% doanh thu 30 ngày, 10% rating.
Trọng số/ngưỡng là điểm khởi đầu để Hà chỉnh, không phải chân lý.

Chạy tay: python -m affvid.win_finder --kol linh
          python -m affvid.win_finder --keyword "sạc dự phòng" --top 5
Cần ADDLIVETAG_API_KEY trong .env. Nếu có thêm SHOPEE_AFFILIATE_ID thì
mỗi ứng viên được gắn sẵn link affiliate (affLink) của Hà qua Product
Data API, kèm sub_id dạng "<kol>-winfinder-<yyyymmdd>-<hạng>" (4 vị trí:
KOL / nguồn WIN Finder / ngày quét / hạng) để đối chiếu đơn trong portal.
Chưa cấu hình Affiliate ID thì chỉ in link sản phẩm thường, link
affiliate vẫn tạo tay như trước.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date

from affvid.addlivetag import (AddlivetagApiError, AddlivetagClient,
                               AddlivetagCredentialsError, MarketProduct,
                               ProductData)
from affvid.config import load_settings

# Từ khoá khởi đầu theo mảng của từng KOL (thiết kế: Linh mỹ phẩm/gia dụng/
# thời trang nữ/mẹ và bé; Minh công nghệ/điện tử/đồ nam). Chỉnh thoải mái —
# đây là danh sách hạt giống, WIN Finder chấm điểm trên mọi từ khoá đưa vào.
KOL_KEYWORDS: dict[str, list[str]] = {
    "linh": ["dầu gội khô", "nước tẩy trang", "son dưỡng môi", "kem chống nắng",
             "miếng dán mụn", "đồ gia dụng nhà bếp", "váy nữ", "đồ dùng cho bé"],
    "minh": ["tai nghe bluetooth", "sạc dự phòng", "cáp sạc nhanh", "đèn led",
             "bàn phím cơ", "chuột không dây", "áo thun nam", "bình giữ nhiệt"],
}

# Ngưỡng lọc cứng v1 (xem docstring module).
MIN_COMMISSION_RATE = 0.05
MIN_RATING = 4.5
MIN_PRICE_VND = 40_000
MAX_PRICE_VND = 500_000
MIN_DAYS_TRACKED = 8
GROWTH_CAP = 10.0


@dataclass
class WinCandidate:
    """Một sản phẩm ứng viên WIN đã chấm điểm.

    ``aff_link`` là link affiliate của Hà (chỉ có khi gắn link thành
    công); ``link_error`` ghi lý do gắn link thất bại — ứng viên vẫn
    dùng được, chỉ là phải tạo link tay.
    """

    product: MarketProduct
    keyword: str
    kol: str | None
    score: float
    aff_link: str | None = None
    sub_id: str | None = None
    link_error: str | None = None
    product_data: ProductData | None = None


def make_sub_id(kol: str | None, rank: int, on: date | None = None) -> str:
    """sub_id cho link WIN Finder: "<kol>-winfinder-<yyyymmdd>-<hạng>".

    4 vị trí trong giới hạn 5 của Shopee: sub1=KOL (hoặc "win" khi quét
    cả hai), sub2=nguồn, sub3=ngày quét, sub4=hạng trong lượt quét.
    """
    return f"{kol or 'win'}-winfinder-{(on or date.today()):%Y%m%d}-{rank}"


def passes_filters(p: MarketProduct) -> bool:
    return (p.commission_rate >= MIN_COMMISSION_RATE
            and p.rating >= MIN_RATING
            and MIN_PRICE_VND <= p.price_vnd <= MAX_PRICE_VND
            and p.days_tracked >= MIN_DAYS_TRACKED
            and p.sold_30d > 0)


def _norm(values: list[float], v: float) -> float:
    lo, hi = min(values), max(values)
    if hi == lo:
        return 0.5
    return (v - lo) / (hi - lo)


def score_products(products: list[MarketProduct]) -> list[tuple[MarketProduct, float]]:
    """Lọc cứng rồi chấm điểm WIN v1, trả về danh sách xếp giảm dần theo điểm.

    Chuẩn hoá trong cùng một tập (thường là một từ khoá) nên điểm chỉ so
    sánh tương đối trong tập đó — đúng cách bản thử 2026-12-11 đã chạy.
    """
    pool = [p for p in products if passes_filters(p)]
    if not pool:
        return []
    sold = [float(p.sold_30d) for p in pool]
    growth = [min(p.growth, GROWTH_CAP) for p in pool]
    comm_money = [float(p.commission_vnd) for p in pool]
    revenue = [float(p.revenue_30d_vnd) for p in pool]
    rating = [p.rating for p in pool]
    scored = []
    for p in pool:
        score = round(100 * (
            0.35 * _norm(sold, float(p.sold_30d))
            + 0.20 * _norm(growth, min(p.growth, GROWTH_CAP))
            + 0.20 * _norm(comm_money, float(p.commission_vnd))
            + 0.15 * _norm(revenue, float(p.revenue_30d_vnd))
            + 0.10 * _norm(rating, p.rating)
        ), 1)
        scored.append((p, score))
    return sorted(scored, key=lambda t: -t[1])


def find_winners(client: AddlivetagClient, keywords: list[str] | None = None,
                 kol: str | None = None, limit_per_keyword: int = 100,
                 top_n: int = 10, affiliate_id: str | None = None,
                 attach_links: bool | None = None,
                 link_date: date | None = None,
                 ) -> tuple[list[WinCandidate], dict[str, str]]:
    """Quét các từ khoá, chấm điểm, trả về top ứng viên WIN toàn cục.

    Từ khoá nào lỗi (API chập chờn) thì bỏ qua và ghi vào dict lỗi trả về
    kèm, không làm hỏng cả lượt quét — dữ liệu cập nhật liên tục nên lượt
    sau quét lại là được.

    Gắn link affiliate: mặc định bật khi có ``affiliate_id`` (truyền
    ``attach_links=False`` để tắt). Chỉ gắn cho top_n ứng viên cuối cùng,
    mỗi ứng viên một sub_id theo make_sub_id. Gắn link lỗi từng sản phẩm
    không làm hỏng lượt quét: ứng viên vẫn trả về với aff_link=None và
    link_error ghi lý do.
    """
    if keywords is None:
        if kol is None:
            keywords = [kw for kws in KOL_KEYWORDS.values() for kw in kws]
        elif kol in KOL_KEYWORDS:
            keywords = KOL_KEYWORDS[kol]
        else:
            raise ValueError(f"win_finder: kol phải là một trong {sorted(KOL_KEYWORDS)}, "
                             f"nhận được {kol!r}")
    candidates: list[WinCandidate] = []
    errors: dict[str, str] = {}
    seen: set[tuple[int, int]] = set()
    for kw in keywords:
        try:
            result = client.market_search(kw, limit=limit_per_keyword, sort="growth")
        except AddlivetagApiError as e:
            errors[kw] = str(e)
            continue
        for product, score in score_products(result.products):
            key = (product.shop_id, product.item_id)
            if key in seen:
                continue
            seen.add(key)
            candidates.append(WinCandidate(product=product, keyword=kw, kol=kol, score=score))
    candidates.sort(key=lambda c: -c.score)
    winners = candidates[:top_n]
    if attach_links is None:
        attach_links = bool(affiliate_id)
    if attach_links and affiliate_id:
        for rank, c in enumerate(winners, 1):
            c.sub_id = make_sub_id(kol, rank, link_date)
            try:
                c.product_data = client.product_data(
                    c.product.item_id, affiliate_id=affiliate_id, sub_id=c.sub_id)
                c.aff_link = c.product_data.aff_link
                if not c.aff_link:
                    c.link_error = ("API không trả affLink (kiểm tra lại "
                                    "SHOPEE_AFFILIATE_ID) — tạo link tay")
            except AddlivetagApiError as e:
                c.link_error = str(e)
    return winners, errors


def _fmt_vnd(n: int) -> str:
    return f"{n:,}".replace(",", ".") + "đ"


def main(argv: list[str] | None = None) -> int:
    """CLI: in bảng ứng viên WIN xếp theo điểm."""
    parser = argparse.ArgumentParser(
        prog="affvid.win_finder",
        description="WIN Finder: tìm sản phẩm WIN từ dữ liệu addlivetag.")
    parser.add_argument("--kol", choices=sorted(KOL_KEYWORDS), default=None,
                        help="Chỉ quét từ khoá của KOL này (mặc định: cả hai).")
    parser.add_argument("--keyword", action="append", default=None, dest="keywords",
                        help="Từ khoá tự chọn (lặp lại được); bỏ qua --kol.")
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--limit", type=int, default=100,
                        help="Số sản phẩm lấy về mỗi từ khoá (tối đa 200).")
    parser.add_argument("--no-links", action="store_true",
                        help="Không gắn link affiliate dù đã cấu hình SHOPEE_AFFILIATE_ID.")
    args = parser.parse_args(argv)
    settings = load_settings()
    try:
        client = AddlivetagClient.from_settings(settings)
    except AddlivetagCredentialsError as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    candidates, errors = find_winners(
        client, keywords=args.keywords, kol=args.kol,
        limit_per_keyword=args.limit, top_n=args.top,
        affiliate_id=settings.shopee_affiliate_id,
        attach_links=False if args.no_links else None)
    for kw, err in errors.items():
        print(f"Cảnh báo: từ khoá {kw!r} lỗi, đã bỏ qua: {err}", file=sys.stderr)
    if not candidates:
        print("Không tìm thấy ứng viên WIN nào qua được bộ lọc.", file=sys.stderr)
        return 1
    for rank, c in enumerate(candidates, 1):
        p = c.product
        print(f"{rank}. [{c.score}] ({c.keyword}) {p.product_name[:70]}")
        print(f"   {_fmt_vnd(p.price_vnd)} | HH {p.commission_pct:g}% "
              f"(~{_fmt_vnd(p.commission_vnd)}/đơn) | bán 30d {p.sold_30d} | "
              f"growth {p.growth:.2f} | {p.rating}★ | {p.shop_name}")
        if c.aff_link:
            print(f"   Link affiliate (sub_id {c.sub_id}): {c.aff_link}")
        else:
            print(f"   {p.product_link}")
            if c.link_error:
                print(f"   Chưa gắn được link affiliate: {c.link_error}")
    if any(c.aff_link for c in candidates):
        print("\nLưu ý: số liệu ước tính từ nguồn không chính thống (cache 6 giờ); "
              "kiểm tra lại giá/hoa hồng trong portal trước khi quay. "
              "Link affiliate đã gắn ID của Hà, hoa hồng ghi nhận về tài khoản của Hà.")
    else:
        print("\nLưu ý: số liệu ước tính từ nguồn không chính thống (cache 6 giờ); "
              "kiểm tra lại giá/hoa hồng trong portal và tạo link affiliate tay trước khi quay "
              "(hoặc cấu hình SHOPEE_AFFILIATE_ID trong .env để gắn link tự động).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
