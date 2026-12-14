"""Addlivetag Data API — nguồn dữ liệu sản phẩm cho WIN Finder.

Bối cảnh: Shopee đã từ chối mở Open API cho tài khoản của Hà (email
2026-12-11, chỉ mở cho một số nhóm KOL/KOC có nhân viên hỗ trợ trực tiếp),
nên client ``affvid.shopee`` chưa chạy live được. WIN Finder dùng Data API
của data.addlivetag.com để tìm sản phẩm WIN thay thế: dữ liệu thị trường
theo từ khoá (lượt bán 30 ngày, tăng trưởng, hoa hồng, đánh giá) cập nhật
liên tục từ kho crawl của họ, cache phía server 6 giờ.

Tài liệu: repo bcat95/shopee-aff, ``docs/market-search-api.md``,
``product-data-api.md`` và ``docs/api-key.md`` (kiểm chứng 2026-12-11,
đã thử live thành công):
- Market Search: GET https://data.addlivetag.com/search/market.php?q=...&limit=...&sort=growth
- Product Data: GET https://data.addlivetag.com/product-data/product-data.php?item_id=...
  Truyền thêm ``affid`` (Affiliate ID của Hà) và ``sub_id`` thì response
  kèm ``affLink`` — long-link affiliate chuẩn 2026 (cơ chế ``an_redir``),
  hoa hồng ghi nhận về tài khoản Shopee Affiliate của Hà. Không truyền
  ``affid`` thì ``affLink = null``. Market Search không trả link affiliate.
- Xác thực: header ``X-API-Key`` (key tạo tại addlivetag.com → API Key).
  Từ 01/10/2026 key là bắt buộc.
- ``commissionRate`` là thập phân (0.115 = 11,5%). ``sold7d`` có thể null.
- Nguồn không chính thống, số liệu là ước tính từ dữ liệu đã crawl
  (không phải toàn sàn Shopee) — chỉ dùng để xếp hạng ứng viên, giá và
  hoa hồng vẫn phải kiểm tra lại trong portal trước khi quay.

Lưu ý vận hành đã gặp khi thử live (2026-12-11):
- User-Agent mặc định của Python bị trả 403 → phải gửi UA kiểu trình duyệt.
- API thỉnh thoảng timeout hoặc trả 401 thoáng qua → thử lại tối đa 3 lần
  với backoff tăng dần.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

import httpx

from affvid.config import Settings
from affvid.models import Product

DEFAULT_ENDPOINT = "https://data.addlivetag.com/search/market.php"
PRODUCT_DATA_ENDPOINT = "https://data.addlivetag.com/product-data/product-data.php"
# UA kiểu trình duyệt: UA mặc định của Python/httpx bị API trả 403 (thử live 2026-12-11).
_BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
# Mã HTTP đáng thử lại: 401/429 thoáng qua và lỗi phía server.
_RETRY_STATUSES = {401, 429, 500, 502, 503, 504}


class AddlivetagApiError(Exception):
    """Lỗi gọi Addlivetag Data API (HTTP, mạng hoặc dữ liệu trả về)."""


class AddlivetagCredentialsError(AddlivetagApiError):
    """Thiếu API key — chưa cấu hình ADDLIVETAG_API_KEY trong .env."""


def _to_int(value: object) -> int:
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return 0


def _to_float(value: object) -> float:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


@dataclass
class MarketProduct:
    """Một sản phẩm trong kết quả Market Search của addlivetag."""

    item_id: int
    shop_id: int
    product_name: str
    shop_name: str = ""
    image_url: str = ""
    product_link: str = ""
    price_vnd: int = 0
    sold_30d: int = 0
    revenue_30d_vnd: int = 0
    growth: float = 0.0
    days_tracked: int = 0
    # Thập phân: 0.115 = hoa hồng 11,5% (khác affvid.shopee dùng phần trăm).
    commission_rate: float = 0.0
    rating: float = 0.0

    @classmethod
    def from_node(cls, node: dict) -> "MarketProduct":
        return cls(
            item_id=_to_int(node.get("itemId")),
            shop_id=_to_int(node.get("shopId")),
            product_name=str(node.get("productName") or ""),
            shop_name=str(node.get("shopName") or ""),
            image_url=str(node.get("imageUrl") or ""),
            product_link=str(node.get("productLink") or ""),
            price_vnd=_to_int(node.get("price")),
            sold_30d=_to_int(node.get("sold30d")),
            revenue_30d_vnd=_to_int(node.get("revenue30d")),
            growth=_to_float(node.get("growth")),
            days_tracked=_to_int(node.get("daysTracked")),
            commission_rate=_to_float(node.get("commissionRate")),
            rating=_to_float(node.get("rating")),
        )

    @property
    def commission_pct(self) -> float:
        """Hoa hồng dạng phần trăm (11.5 = 11,5%) cho khớp Product.commission_pct."""
        return round(self.commission_rate * 100, 2)

    @property
    def commission_vnd(self) -> int:
        """Tiền hoa hồng kỳ vọng cho mỗi đơn (VNĐ, ước tính)."""
        return round(self.price_vnd * self.commission_rate)

    def to_product(self, affiliate_url: str, highlights: list[str] | None = None) -> Product:
        """Đổi thành Product của affvid.

        ``affiliate_url`` phải là link affiliate của Hà (``affLink`` từ
        product_data hoặc link tạo tay) — ``product_link`` không phải
        link affiliate, đăng link đó thì không có hoa hồng.
        Ảnh để trống như ProductOffer.to_product: tư liệu lấy ở bước sau.
        """
        if highlights is None:
            highlights = []
            if self.sold_30d:
                highlights.append(f"Đã bán {self.sold_30d:,}/30 ngày".replace(",", "."))
            if self.rating:
                highlights.append(f"Đánh giá {self.rating}★")
            if self.commission_rate:
                highlights.append(f"Hoa hồng {self.commission_pct:g}%")
        return Product(name=self.product_name, price_vnd=self.price_vnd,
                       commission_pct=self.commission_pct, highlights=highlights,
                       affiliate_url=affiliate_url, images=[])


@dataclass
class ProductData:
    """Chi tiết một sản phẩm từ Product Data API, kèm link affiliate.

    ``aff_link`` chỉ có khi gọi kèm ``affiliate_id`` của Hà; hoa hồng từ
    link này ghi nhận về tài khoản Shopee Affiliate của Hà (addlivetag chỉ
    dựng link, không giữ tiền). Số hoa hồng là ước tính của nguồn theo
    cấu hình tier phía server — kiểm tra lại trong portal.
    """

    item_id: int
    shop_id: int = 0
    product_name: str = ""
    shop_name: str = ""
    price_vnd: int = 0
    sales: int = 0
    image_url: str = ""
    product_link: str = ""
    rating: float = 0.0
    # Hoa hồng ước tính mỗi đơn (VNĐ): tổng = seller (Xtra) + Shopee (Sàn).
    commission_vnd: int = 0
    seller_commission_vnd: int = 0
    shopee_commission_vnd: int = 0
    is_xtra: bool = False
    has_seller_commission: bool = False
    has_shopee_commission: bool = False
    is_capped: bool = False
    cap_raw_vnd: int = 0
    # Tỷ lệ hoa hồng thập phân (0.02 = 2%) nếu API trả; total dạng phần trăm.
    seller_rate: float = 0.0
    shopee_rate: float = 0.0
    total_rate_percent: float = 0.0
    origin_link: str | None = None
    affiliate_id: str | None = None
    sub_id: str | None = None
    aff_link: str | None = None
    last_update: str = ""
    data_source: str = ""

    @classmethod
    def from_node(cls, node: dict) -> "ProductData":
        def _str_or_none(v: object) -> str | None:
            return str(v) if v else None
        return cls(
            item_id=_to_int(node.get("itemId")),
            shop_id=_to_int(node.get("shopId")),
            product_name=str(node.get("productName") or ""),
            shop_name=str(node.get("shopName") or ""),
            price_vnd=_to_int(node.get("price")),
            sales=_to_int(node.get("sales")),
            image_url=str(node.get("imageUrl") or ""),
            product_link=str(node.get("productLink") or ""),
            rating=_to_float(node.get("rating")),
            commission_vnd=_to_int(node.get("commission")),
            seller_commission_vnd=_to_int(node.get("sellerComFinal")),
            shopee_commission_vnd=_to_int(node.get("shopeeComFinal")),
            is_xtra=bool(node.get("isXtra")),
            has_seller_commission=bool(node.get("hasSellerCommission")),
            has_shopee_commission=bool(node.get("hasShopeeCommission")),
            is_capped=bool(node.get("isCapped")),
            cap_raw_vnd=_to_int(node.get("capRaw")),
            seller_rate=_to_float(node.get("sellerRate")),
            shopee_rate=_to_float(node.get("shopeeRate")),
            total_rate_percent=_to_float(node.get("totalRatePercent")),
            origin_link=_str_or_none(node.get("originLink")),
            affiliate_id=_str_or_none(node.get("affiliateId")),
            sub_id=_str_or_none(node.get("subId")),
            aff_link=_str_or_none(node.get("affLink")),
            last_update=str(node.get("lastUpdate") or ""),
            data_source=str(node.get("dataSource") or ""),
        )


@dataclass
class MarketResult:
    """Kết quả Market Search cho một từ khoá."""

    keyword: str
    products: list[MarketProduct] = field(default_factory=list)
    total_products: int = 0
    # Điểm "đại dương xanh" 0–100 của nguồn; ngưỡng chưa hiệu chỉnh,
    # chỉ so sánh tương đối giữa các từ khoá (theo tài liệu API).
    blue_ocean_score: float = 0.0
    avg_commission_rate: float = 0.0


class AddlivetagClient:
    """Client Addlivetag Data API. Không gọi mạng lúc import hay khởi tạo."""

    def __init__(self, api_key: str | None, endpoint: str = DEFAULT_ENDPOINT,
                 product_endpoint: str = PRODUCT_DATA_ENDPOINT,
                 timeout_s: float = 45.0, max_retries: int = 3,
                 http_client: httpx.Client | None = None,
                 sleep: Callable[[float], None] | None = None):
        if not api_key:
            raise AddlivetagCredentialsError(
                "addlivetag: thiếu ADDLIVETAG_API_KEY trong .env — đăng ký "
                "addlivetag.com rồi vào mục API Key → Tạo Key. Chưa có key "
                "thì WIN Finder không chạy, tool vẫn dùng chế độ nhập tay.")
        self.api_key = api_key
        self.endpoint, self.product_endpoint = endpoint, product_endpoint
        self.timeout_s = timeout_s
        self.max_retries = max(1, max_retries)
        self._http_client = http_client
        self._sleep = sleep or time.sleep

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs) -> "AddlivetagClient":
        return cls(settings.addlivetag_api_key, **kwargs)

    def _get_json(self, endpoint: str, params: dict) -> dict:
        """GET JSON với retry/backoff cho lỗi thoáng qua (401/429/5xx, mạng)."""
        headers = {"Accept": "application/json", "User-Agent": _BROWSER_UA,
                   "X-API-Key": self.api_key}
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            if attempt:
                self._sleep(2 ** (attempt - 1))  # backoff 1s, 2s, 4s...
            try:
                http = self._http_client
                if http is None:
                    with httpx.Client(timeout=self.timeout_s) as http:
                        resp = http.get(endpoint, params=params, headers=headers)
                else:
                    resp = http.get(endpoint, params=params, headers=headers)
            except httpx.HTTPError as e:
                last_error = AddlivetagApiError(
                    f"addlivetag: không gọi được {endpoint}: {e}")
                continue
            if resp.status_code in _RETRY_STATUSES and attempt < self.max_retries - 1:
                last_error = AddlivetagApiError(
                    f"addlivetag: HTTP {resp.status_code} {resp.text[:200]}")
                continue
            if resp.status_code >= 400:
                raise AddlivetagApiError(
                    f"addlivetag: HTTP {resp.status_code} {resp.text[:200]}")
            try:
                body = resp.json()
            except ValueError as e:
                raise AddlivetagApiError(
                    f"addlivetag: trả về không phải JSON: {resp.text[:200]}") from e
            if isinstance(body, dict) and body.get("status") == "error":
                raise AddlivetagApiError(
                    f"addlivetag: {body.get('error') or body.get('message') or body}")
            return body
        raise last_error or AddlivetagApiError("addlivetag: gọi API thất bại")

    def market_search(self, keyword: str, limit: int = 100,
                      sort: str = "growth") -> MarketResult:
        """Tìm sản phẩm theo từ khoá kèm chỉ số thị trường.

        sort hợp lệ theo tài liệu: revenue_all, revenue_30d, sales,
        sold_30d, price, comm_rate, growth, rating_star. limit tối đa 200.
        """
        if not keyword.strip():
            raise ValueError("addlivetag: keyword không được trống")
        params = {"q": keyword, "limit": min(max(limit, 1), 200), "sort": sort}
        body = self._get_json(self.endpoint, params)
        market = body.get("market") or {}
        return MarketResult(
            keyword=keyword,
            products=[MarketProduct.from_node(n) for n in body.get("products") or []],
            total_products=_to_int(market.get("totalProducts")),
            blue_ocean_score=_to_float(market.get("blueOceanScore")),
            avg_commission_rate=_to_float(market.get("avgCommissionRate")),
        )

    def product_data(self, item_id: int, affiliate_id: str | None = None,
                     sub_id: str | None = None) -> ProductData:
        """Chi tiết một sản phẩm; kèm ``affiliate_id`` thì có link affiliate.

        ``affiliate_id`` là Affiliate ID Shopee của Hà (SHOPEE_AFFILIATE_ID
        trong .env, không hardcode). ``sub_id`` tối đa 5 vị trí nối bằng
        "-" để theo dõi nguồn đơn trong portal. Không truyền affiliate_id
        thì ``aff_link`` là None.
        """
        if not item_id or int(item_id) <= 0:
            raise ValueError("addlivetag: item_id phải là số dương")
        params: dict = {"item_id": int(item_id)}
        if affiliate_id:
            params["affid"] = str(affiliate_id)
        if sub_id:
            params["sub_id"] = sub_id
        body = self._get_json(self.product_endpoint, params)
        node = body.get("productInfo")
        if not isinstance(node, dict) or not node:
            raise AddlivetagApiError(
                f"addlivetag: không có dữ liệu sản phẩm item_id={item_id}: "
                f"{str(body)[:200]}")
        return ProductData.from_node(node)
