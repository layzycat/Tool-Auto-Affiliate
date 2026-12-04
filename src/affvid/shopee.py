"""Shopee Affiliate Open API (GraphQL) — tìm sản phẩm hot và tạo link affiliate.

Luồng hằng ngày trong thiết kế (§7.1): tìm sản phẩm qua Open API, chấm điểm
độ hot × hoa hồng × giá × đánh giá, rồi lấy link affiliate cho từng sản phẩm.
Chế độ nhập tay (Product.from_dir) vẫn là mặc định cho tới khi có App ID +
Secret trong .env — client này chỉ chạy khi đã cấu hình đủ.

Đã kiểm chứng từ nguồn công khai (2026-12-04, KHÔNG có tài khoản thật để thử live):
- Endpoint Việt Nam: https://open-api.affiliate.shopee.vn/graphql
  (mặc định của SDK my_shopee_api trên pub.dev; plugin Manila Stack liệt kê
  cùng endpoint cho Vietnam).
- Xác thực: header ``Authorization: SHA256 Credential={app_id},
  Timestamp={unix_seconds}, Signature={signature}`` với
  ``signature = sha256(app_id + timestamp + payload + secret)`` (payload là
  đúng chuỗi JSON body gửi đi). Ba SDK độc lập dùng cùng công thức:
  Shopee.Affiliate (NuGet, Greco Labs), my_shopee_api (pub.dev), api-mcp.
- Query ``productOfferV2`` và mutation ``generateShortLink`` với đúng tên
  trường dùng dưới đây — trích từ mã nguồn my_shopee_api (pub.dev).

CHƯA XÁC MINH — cần kiểm tra lại khi Hà có App ID + Secret thật:
- Endpoint VN có nhận request hay không (chưa thử live lần nào).
- Đơn vị của ``commissionRate`` (giả định là phần trăm, vd 12.0 = 12%).
- Ý nghĩa các giá trị ``sortType`` (chỉ biết sortType=1 là sắp theo liên quan
  và bắt buộc kèm keyword, theo my_shopee_api).
- ``priceMin``/``priceMax`` trả về chuỗi hay số (code chấp nhận cả hai).
Các chỗ chưa xác minh được gom ở hàm ``_to_int``/``_to_float`` và ghi chú
``CHƯA XÁC MINH`` trong code — sửa một chỗ là xong, không phải viết lại client.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import httpx

from affvid.config import Settings, load_settings
from affvid.models import Product

# Endpoint mặc định cho thị trường Việt Nam (đã kiểm chứng từ 2 nguồn, xem docstring).
DEFAULT_ENDPOINT = "https://open-api.affiliate.shopee.vn/graphql"
# Shopee chỉ nhận tối đa 5 sub_id cho mỗi link (theo my_shopee_api).
MAX_SUB_IDS = 5

_OFFER_FIELDS = ("itemId shopId productName imageUrl priceMin priceMax shopName "
                 "productLink offerLink commissionRate sales ratingStar")


class ShopeeApiError(Exception):
    """Lỗi gọi Shopee Affiliate Open API (HTTP, GraphQL hoặc dữ liệu trả về)."""


class ShopeeCredentialsError(ShopeeApiError):
    """Thiếu App ID / Secret — chưa cấu hình quyền Open API trong .env."""


def _to_int(value: object) -> int:
    try:
        return int(float(str(value)))  # chấp nhận cả "199000" lẫn 199000
    except (TypeError, ValueError):
        return 0


def _to_float(value: object) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


@dataclass
class ProductOffer:
    """Một sản phẩm trong danh sách ưu đãi affiliate của Shopee."""

    shop_id: int
    item_id: int
    product_name: str
    image_url: str = ""
    price_min_vnd: int = 0
    price_max_vnd: int = 0
    shop_name: str = ""
    product_link: str = ""
    offer_link: str = ""
    # CHƯA XÁC MINH đơn vị: giả định là phần trăm (12.0 = hoa hồng 12%).
    commission_rate: float = 0.0
    sales: int = 0
    rating_star: float = 0.0

    @classmethod
    def from_node(cls, node: dict) -> "ProductOffer":
        return cls(
            shop_id=_to_int(node.get("shopId")),
            item_id=_to_int(node.get("itemId")),
            product_name=str(node.get("productName") or ""),
            image_url=str(node.get("imageUrl") or ""),
            price_min_vnd=_to_int(node.get("priceMin")),
            price_max_vnd=_to_int(node.get("priceMax")),
            shop_name=str(node.get("shopName") or ""),
            product_link=str(node.get("productLink") or ""),
            offer_link=str(node.get("offerLink") or ""),
            commission_rate=_to_float(node.get("commissionRate")),
            sales=_to_int(node.get("sales")),
            rating_star=_to_float(node.get("ratingStar")),
        )

    def to_product(self, affiliate_url: str, highlights: list[str] | None = None) -> Product:
        """Đổi offer thành Product của affvid.

        Ảnh (images) để trống: tư liệu ảnh/video lấy ở bước sau của pipeline
        (thiết kế §7.1 bước 3), Product này chỉ mang tên/giá/hoa hồng/link.
        """
        if highlights is None:
            highlights = []
            if self.sales:
                highlights.append(f"Đã bán {self.sales:,}".replace(",", "."))
            if self.rating_star:
                highlights.append(f"Đánh giá {self.rating_star}★")
            if self.commission_rate:
                highlights.append(f"Hoa hồng {self.commission_rate:g}%")
        return Product(name=self.product_name, price_vnd=self.price_min_vnd,
                       commission_pct=self.commission_rate, highlights=highlights,
                       affiliate_url=affiliate_url, images=[])


@dataclass
class OfferPage:
    offers: list[ProductOffer] = field(default_factory=list)
    page: int = 1
    limit: int = 20
    has_next_page: bool = False


def score_offer(offer: ProductOffer) -> float:
    """Chấm điểm hot của sản phẩm theo thiết kế §7.1: lượt bán × hoa hồng × đánh giá.

    Giá không nhân vào điểm mà dùng làm bộ lọc (min/max) ở list_offers, vì
    nhân thẳng giá sẽ ưu tiên đồ đắt tiền. Dữ liệu "xu hướng" API không trả
    về nên lượt bán làm đại diện cho độ hot.
    """
    return offer.sales * offer.commission_rate * offer.rating_star


class ShopeeAffiliateClient:
    """Client Shopee Affiliate Open API. Không gọi mạng lúc import hay khởi tạo."""

    def __init__(self, app_id: str | None, secret: str | None,
                 endpoint: str = DEFAULT_ENDPOINT, timeout_s: float = 20.0,
                 http_client: httpx.Client | None = None,
                 clock: Callable[[], float] | None = None):
        if not app_id or not secret:
            raise ShopeeCredentialsError(
                "shopee: thiếu SHOPEE_APP_ID hoặc SHOPEE_SECRET trong .env — "
                "lấy trong portal affiliate Shopee, mục \"Mở API\" / \"Open API\". "
                "Chưa có quyền thì tool vẫn chạy bằng chế độ nhập tay.")
        self.app_id, self.secret = app_id, secret
        self.endpoint, self.timeout_s = endpoint, timeout_s
        self._http_client = http_client
        self._clock = clock or time.time

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs) -> "ShopeeAffiliateClient":
        return cls(settings.shopee_app_id, settings.shopee_secret,
                   endpoint=settings.shopee_endpoint, **kwargs)

    # --- ký request (đã kiểm chứng công thức từ 3 SDK độc lập) ---
    def _sign(self, payload: str, timestamp: int) -> str:
        raw = f"{self.app_id}{timestamp}{payload}{self.secret}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _execute(self, query: str) -> dict:
        payload = json.dumps({"query": query}, ensure_ascii=False, separators=(",", ":"))
        timestamp = int(self._clock())
        headers = {
            "Content-Type": "application/json",
            "Authorization": (f"SHA256 Credential={self.app_id}, Timestamp={timestamp}, "
                              f"Signature={self._sign(payload, timestamp)}"),
        }
        http = self._http_client
        try:
            if http is None:
                with httpx.Client(timeout=self.timeout_s) as http:
                    resp = http.post(self.endpoint, content=payload.encode("utf-8"), headers=headers)
            else:
                resp = http.post(self.endpoint, content=payload.encode("utf-8"), headers=headers)
        except httpx.HTTPError as e:
            raise ShopeeApiError(f"shopee: không gọi được {self.endpoint}: {e}") from e
        if resp.status_code >= 400:
            raise ShopeeApiError(f"shopee: HTTP {resp.status_code} {resp.text[:200]}")
        try:
            body = resp.json()
        except ValueError as e:
            raise ShopeeApiError(f"shopee: trả về không phải JSON: {resp.text[:200]}") from e
        if body.get("errors"):
            msgs = "; ".join(str(e.get("message", e)) for e in body["errors"][:3])
            raise ShopeeApiError(f"shopee: GraphQL lỗi: {msgs}")
        data = body.get("data")
        if not isinstance(data, dict):
            raise ShopeeApiError(f"shopee: thiếu trường data trong trả về: {resp.text[:200]}")
        return data

    # --- tìm sản phẩm ---
    def list_offers(self, keyword: str | None = None, category_id: int | None = None,
                    shop_id: int | None = None, item_id: int | None = None,
                    sort_type: int | None = None, is_ams_offer: bool | None = None,
                    is_key_seller: bool | None = None, page: int = 1, limit: int = 20,
                    min_price_vnd: int | None = None, max_price_vnd: int | None = None,
                    min_commission_pct: float | None = None) -> OfferPage:
        """Lấy một trang ưu đãi sản phẩm. Lọc giá/hoa hồng là lọc ở phía client
        (query productOfferV2 đã kiểm chứng không có tham số lọc này)."""
        if sort_type == 1 and not (keyword or "").strip():
            raise ValueError("shopee: sort_type=1 (sắp theo liên quan) bắt buộc kèm keyword")
        args: dict[str, object] = {"page": page, "limit": limit}
        if keyword is not None:
            args["keyword"] = keyword
        if category_id is not None:
            args["productCatId"] = category_id
        if shop_id is not None:
            args["shopId"] = shop_id
        if item_id is not None:
            args["itemId"] = item_id
        if sort_type is not None:
            args["sortType"] = sort_type
        if is_ams_offer is not None:
            args["isAMSOffer"] = is_ams_offer
        if is_key_seller is not None:
            args["isKeySeller"] = is_key_seller
        arg_str = ", ".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in args.items())
        query = (f"query {{ productOfferV2({arg_str}) {{ nodes {{ {_OFFER_FIELDS} }} "
                 "pageInfo { page limit hasNextPage } } }")
        data = self._execute(query)
        conn = data.get("productOfferV2")
        if not isinstance(conn, dict):
            raise ShopeeApiError("shopee: thiếu trường productOfferV2 trong trả về")
        offers = [ProductOffer.from_node(n) for n in conn.get("nodes") or []]
        if min_price_vnd is not None:
            offers = [o for o in offers if o.price_min_vnd >= min_price_vnd]
        if max_price_vnd is not None:
            offers = [o for o in offers if o.price_min_vnd <= max_price_vnd]
        if min_commission_pct is not None:
            offers = [o for o in offers if o.commission_rate >= min_commission_pct]
        info = conn.get("pageInfo") or {}
        return OfferPage(offers=offers, page=_to_int(info.get("page") or page),
                         limit=_to_int(info.get("limit") or limit),
                         has_next_page=bool(info.get("hasNextPage", False)))

    def get_offer(self, shop_id: int, item_id: int) -> ProductOffer | None:
        """Lấy đúng một ưu đãi theo shop/item. Trả None nếu sản phẩm không có
        trong danh sách ưu đãi affiliate (không phải lỗi hết hàng)."""
        page = self.list_offers(shop_id=shop_id, item_id=item_id, limit=1)
        return page.offers[0] if page.offers else None

    def find_candidates(self, keyword: str, limit: int = 5, page_limit: int = 20,
                        **filters) -> list[ProductOffer]:
        """Tìm sản phẩm ứng viên cho pipeline hằng ngày (thiết kế §7.1 bước 1):
        lấy một trang theo keyword rồi xếp theo điểm hot, trả về top `limit`."""
        page = self.list_offers(keyword=keyword, limit=page_limit, **filters)
        return sorted(page.offers, key=score_offer, reverse=True)[:limit]

    # --- tạo link affiliate ---
    def generate_short_link(self, origin_url: str, sub_ids: tuple[str, ...] | list[str] = ()) -> str:
        """Tạo short link affiliate (vd https://s.shopee.vn/...) cho một URL sản phẩm.

        sub_ids: tối đa 5 mã theo dõi — thiết kế §7.4 yêu cầu một mã riêng cho
        từng video và từng nền tảng, vd ["vid012", "fb"].
        """
        parsed = urlparse(origin_url)
        if parsed.scheme != "https" or "shopee" not in parsed.netloc:
            raise ValueError(f"shopee: origin_url phải là URL Shopee https, nhận được {origin_url!r}")
        sub_ids = list(sub_ids)
        if len(sub_ids) > MAX_SUB_IDS:
            raise ValueError(f"shopee: tối đa {MAX_SUB_IDS} sub_id, nhận được {len(sub_ids)}")
        if any(not isinstance(s, str) or not s for s in sub_ids):
            raise ValueError("shopee: mỗi sub_id phải là chuỗi không rỗng")
        query = ("mutation { generateShortLink(input: { originUrl: "
                 f"{json.dumps(origin_url, ensure_ascii=False)}, "
                 f"subIds: {json.dumps(sub_ids, ensure_ascii=False)} }}) {{ shortLink }} }}")
        data = self._execute(query)
        result = data.get("generateShortLink")
        short = result.get("shortLink") if isinstance(result, dict) else None
        if not isinstance(short, str) or not short.startswith("https://"):
            raise ShopeeApiError(f"shopee: shortLink trả về không hợp lệ: {short!r}")
        return short

    def offer_short_link(self, offer: ProductOffer, sub_ids: tuple[str, ...] | list[str] = ()) -> str:
        """Tạo short link cho một offer đã lấy được (dùng offer_link nếu có)."""
        url = offer.offer_link or offer.product_link
        if not url:
            raise ValueError("shopee: offer không có product_link/offer_link để tạo short link")
        return self.generate_short_link(url, sub_ids)

    def check_connection(self) -> bool:
        """Kiểm tra nhanh App ID + Secret có gọi được API không (1 query nhỏ)."""
        self.list_offers(limit=1)
        return True


def main(argv: list[str] | None = None) -> int:
    """CLI nhỏ để thử client và lấy sản phẩm ứng viên cho pipeline hằng ngày.

    Dùng: python -m affvid.shopee check
          python -m affvid.shopee search --keyword "máy xay sinh tố" --limit 5
          python -m affvid.shopee shortlink --url https://shopee.vn/product/1/2 --sub-id vid001 --sub-id fb
    """
    parser = argparse.ArgumentParser(prog="affvid.shopee",
                                     description="Shopee Affiliate Open API: tìm sản phẩm, tạo short link.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_search = sub.add_parser("search", help="Tìm sản phẩm ứng viên, in ra JSON xếp theo điểm hot.")
    p_search.add_argument("--keyword", required=True)
    p_search.add_argument("--limit", type=int, default=5)
    p_search.add_argument("--min-price", type=int, default=None)
    p_search.add_argument("--max-price", type=int, default=None)
    p_search.add_argument("--min-commission", type=float, default=None)
    p_link = sub.add_parser("shortlink", help="Tạo short link affiliate cho một URL sản phẩm.")
    p_link.add_argument("--url", required=True)
    p_link.add_argument("--sub-id", action="append", default=[], dest="sub_ids")
    sub.add_parser("check", help="Kiểm tra App ID + Secret có gọi được API không.")
    args = parser.parse_args(argv)
    try:
        client = ShopeeAffiliateClient.from_settings(load_settings())
    except ShopeeCredentialsError as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    try:
        if args.cmd == "check":
            client.check_connection()
            print(f"Shopee API: kết nối OK ({client.endpoint})")
        elif args.cmd == "search":
            offers = client.find_candidates(args.keyword, limit=args.limit,
                                            min_price_vnd=args.min_price,
                                            max_price_vnd=args.max_price,
                                            min_commission_pct=args.min_commission)
            print(json.dumps([asdict(o) for o in offers], ensure_ascii=False, indent=2))
        elif args.cmd == "shortlink":
            print(client.generate_short_link(args.url, args.sub_ids))
    except (ShopeeApiError, ValueError) as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
