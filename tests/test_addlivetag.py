"""Test client Addlivetag Data API — toàn bộ bằng mock, không gọi mạng thật."""
import httpx
import pytest
import respx

from affvid.addlivetag import (DEFAULT_ENDPOINT, AddlivetagApiError,
                               AddlivetagClient, AddlivetagCredentialsError,
                               MarketProduct)
from affvid.config import Settings

KEY = "test-key-48-hex"


def _node(item_id=2, shop_id=1, name="Sạc dự phòng 20000mAh", price=332000,
          sold30d=1367, revenue30d=453_000_000, growth=9.02, days=35,
          commission=0.115, rating=4.9):
    return {"itemId": item_id, "shopId": shop_id, "productName": name,
            "shopName": "Shop Demo", "imageUrl": "https://example.com/p.jpg",
            "productLink": f"https://shopee.vn/product/{shop_id}/{item_id}",
            "price": price, "sold7d": None, "sold30d": sold30d,
            "revenue30d": revenue30d, "growth": growth, "daysTracked": days,
            "commissionRate": commission, "rating": rating}


def _response(nodes):
    return {"status": "success",
            "market": {"totalProducts": 11969, "blueOceanScore": 40.4,
                       "avgCommissionRate": 0.08},
            "products": nodes}


def _client(**kw):
    kw.setdefault("sleep", lambda s: None)  # test không chờ backoff thật
    return AddlivetagClient(KEY, **kw)


def test_missing_key_raises_vietnamese_error():
    with pytest.raises(AddlivetagCredentialsError, match="ADDLIVETAG_API_KEY"):
        AddlivetagClient(None)
    with pytest.raises(AddlivetagCredentialsError):
        AddlivetagClient.from_settings(Settings(_env_file=None))


@respx.mock
def test_market_search_parses_products_and_market():
    route = respx.get(DEFAULT_ENDPOINT).mock(
        return_value=httpx.Response(200, json=_response([_node(), _node(item_id=3, sold30d=10)])))
    result = _client().market_search("sạc dự phòng", limit=100)
    assert result.keyword == "sạc dự phòng"
    assert result.total_products == 11969
    assert result.blue_ocean_score == 40.4
    assert len(result.products) == 2
    first = result.products[0]
    assert isinstance(first, MarketProduct)
    assert (first.price_vnd, first.sold_30d, first.days_tracked) == (332000, 1367, 35)
    assert first.commission_rate == 0.115
    assert first.commission_pct == 11.5
    assert first.commission_vnd == 38180
    # Header xác thực + UA trình duyệt (UA mặc định bị API trả 403).
    req = route.calls[0].request
    assert req.headers["X-API-Key"] == KEY
    assert "Mozilla" in req.headers["User-Agent"]
    assert req.url.params["q"] == "sạc dự phòng"
    assert req.url.params["sort"] == "growth"


@respx.mock
def test_market_search_retries_transient_401_then_succeeds():
    route = respx.get(DEFAULT_ENDPOINT).mock(side_effect=[
        httpx.Response(401, json={"status": "error", "message": "unauthorized"}),
        httpx.Response(200, json=_response([_node()])),
    ])
    result = _client().market_search("sạc dự phòng")
    assert len(result.products) == 1
    assert route.call_count == 2


@respx.mock
def test_market_search_gives_up_after_max_retries():
    route = respx.get(DEFAULT_ENDPOINT).mock(
        return_value=httpx.Response(503, text="busy"))
    with pytest.raises(AddlivetagApiError, match="503"):
        _client(max_retries=3).market_search("sạc dự phòng")
    assert route.call_count == 3


@respx.mock
def test_market_search_api_error_status_raises():
    respx.get(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(
        200, json={"status": "error", "error": "Thiếu tham số q", "reason": "missing_query"}))
    with pytest.raises(AddlivetagApiError, match="Thiếu tham số q"):
        _client().market_search("x")


def test_market_search_rejects_empty_keyword():
    with pytest.raises(ValueError, match="keyword"):
        _client().market_search("   ")


def test_to_product_uses_manual_affiliate_url():
    product = MarketProduct.from_node(_node())
    p = product.to_product("https://s.shopee.vn/abc123")
    assert p.name == "Sạc dự phòng 20000mAh"
    assert p.price_vnd == 332000
    assert p.commission_pct == 11.5
    assert p.affiliate_url == "https://s.shopee.vn/abc123"
    assert p.images == []
    assert any("1.367" in h for h in p.highlights)


def _product_info(aff_link=None, affiliate_id=None, sub_id=None):
    return {"status": "success", "productInfo": {
        "itemId": 43522189624, "shopId": 1625185646,
        "productName": "Pin Sạc Dự Phòng 22.5W 20000mAh",
        "shopName": "Vention Official Store", "price": 332000, "sales": 5000,
        "imageUrl": "https://example.com/p.jpg",
        "productLink": "https://shopee.vn/product/1625185646/43522189624",
        "rating": "4.90", "commission": 38180, "sellerComFinal": 30000,
        "shopeeComFinal": 8180, "isXtra": True, "hasSellerCommission": True,
        "hasShopeeCommission": True, "isCapped": False, "capRaw": 40000,
        "sellerRate": 0.09, "shopeeRate": 0.025, "totalRatePercent": 11.5,
        "originLink": "https://shopee.vn/product/1625185646/43522189624",
        "affiliateId": affiliate_id, "subId": sub_id, "affLink": aff_link,
        "lastUpdate": "2026-12-11 10:00:00", "dataSource": "db"}}


@respx.mock
def test_product_data_with_affiliate_id_returns_aff_link():
    from affvid.addlivetag import PRODUCT_DATA_ENDPOINT
    fake_id = "12345678901"
    aff = ("https://s.shopee.vn/an_redir?origin_link=https%3A%2F%2Fshopee.vn"
           f"%2Fproduct%2F1625185646%2F43522189624&affiliate_id={fake_id}"
           "&sub_id=minh-winfinder-20261211-1")
    route = respx.get(PRODUCT_DATA_ENDPOINT).mock(return_value=httpx.Response(
        200, json=_product_info(aff, fake_id, "minh-winfinder-20261211-1")))
    data = _client().product_data(43522189624, affiliate_id=fake_id,
                                  sub_id="minh-winfinder-20261211-1")
    assert data.aff_link == aff
    assert data.affiliate_id == fake_id
    assert data.sub_id == "minh-winfinder-20261211-1"
    assert (data.commission_vnd, data.seller_commission_vnd,
            data.shopee_commission_vnd) == (38180, 30000, 8180)
    assert data.total_rate_percent == 11.5
    assert data.is_xtra is True
    req = route.calls[0].request
    assert req.headers["X-API-Key"] == KEY
    assert "Mozilla" in req.headers["User-Agent"]
    assert req.url.params["item_id"] == "43522189624"
    assert req.url.params["affid"] == fake_id
    assert req.url.params["sub_id"] == "minh-winfinder-20261211-1"


@respx.mock
def test_product_data_without_affiliate_id_has_no_aff_link():
    from affvid.addlivetag import PRODUCT_DATA_ENDPOINT
    route = respx.get(PRODUCT_DATA_ENDPOINT).mock(
        return_value=httpx.Response(200, json=_product_info()))
    data = _client().product_data(43522189624)
    assert data.aff_link is None
    assert data.affiliate_id is None
    assert "affid" not in route.calls[0].request.url.params


@respx.mock
def test_product_data_retries_transient_error():
    from affvid.addlivetag import PRODUCT_DATA_ENDPOINT
    route = respx.get(PRODUCT_DATA_ENDPOINT).mock(side_effect=[
        httpx.Response(503, text="busy"),
        httpx.Response(200, json=_product_info()),
    ])
    assert _client().product_data(43522189624).item_id == 43522189624
    assert route.call_count == 2


def test_product_data_rejects_bad_item_id():
    with pytest.raises(ValueError, match="item_id"):
        _client().product_data(0)
