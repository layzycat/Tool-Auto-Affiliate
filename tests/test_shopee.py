"""Test client Shopee Affiliate Open API — toàn bộ bằng mock, không gọi mạng thật."""
import hashlib
import json
import re

import httpx
import pytest
import respx

from affvid.config import Settings
from affvid.shopee import (DEFAULT_ENDPOINT, ProductOffer, ShopeeAffiliateClient,
                           ShopeeApiError, ShopeeCredentialsError, score_offer)

APP_ID, SECRET = "APP123", "SECRET456"
TS = 1796000000  # timestamp cố định để kiểm tra chữ ký


def _settings(**over):
    kw = dict(_env_file=None, shopee_app_id=APP_ID, shopee_secret=SECRET)
    kw.update(over)
    return Settings(**kw)


def _client(**kw):
    return ShopeeAffiliateClient(APP_ID, SECRET, clock=lambda: float(TS), **kw)


def _offer_node(item_id=2, shop_id=1, name="Máy xay sinh tố mini", price_min="199000",
                price_max="250000", commission="12.0", sales=1500, rating="4.8"):
    return {"itemId": item_id, "shopId": shop_id, "productName": name,
            "imageUrl": "https://example.com/p.jpg", "priceMin": price_min,
            "priceMax": price_max, "shopName": "Shop Demo",
            "productLink": f"https://shopee.vn/product/{shop_id}/{item_id}",
            "offerLink": f"https://shopee.vn/product/{shop_id}/{item_id}?aff=1",
            "commissionRate": commission, "sales": sales, "ratingStar": rating}


def _offers_response(nodes):
    return {"data": {"productOfferV2": {
        "nodes": nodes, "pageInfo": {"page": 1, "limit": 20, "hasNextPage": False}}}}


@respx.mock
def test_signing_header_matches_sha256_formula():
    route = respx.post(DEFAULT_ENDPOINT).mock(
        return_value=httpx.Response(200, json=_offers_response([])))
    _client().list_offers(keyword="xay sinh tố")
    req = route.calls[0].request
    payload = req.content.decode("utf-8")
    expected_sig = hashlib.sha256(f"{APP_ID}{TS}{payload}{SECRET}".encode("utf-8")).hexdigest()
    auth = req.headers["Authorization"]
    assert auth == (f"SHA256 Credential={APP_ID}, Timestamp={TS}, Signature={expected_sig}")
    assert json.loads(payload)["query"].startswith("query { productOfferV2(")


@respx.mock
def test_list_offers_parses_nodes_and_page_info():
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(
        200, json=_offers_response([_offer_node(), _offer_node(item_id=3, sales=10)])))
    page = _client().list_offers(keyword="xay sinh tố", limit=20)
    assert (page.page, page.limit, page.has_next_page) == (1, 20, False)
    assert len(page.offers) == 2
    first = page.offers[0]
    assert isinstance(first, ProductOffer)
    assert (first.product_name, first.price_min_vnd, first.price_max_vnd) == (
        "Máy xay sinh tố mini", 199000, 250000)
    assert (first.commission_rate, first.sales, first.rating_star) == (12.0, 1500, 4.8)
    assert first.shop_name == "Shop Demo"


@respx.mock
def test_list_offers_client_side_filters():
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(200, json=_offers_response([
        _offer_node(item_id=2, price_min="99000", commission="5.0"),
        _offer_node(item_id=3, price_min="299000", commission="20.0"),
        _offer_node(item_id=4, price_min="199000", commission="12.0"),
    ])))
    page = _client().list_offers(min_price_vnd=150000, max_price_vnd=250000,
                                 min_commission_pct=10.0)
    assert [o.item_id for o in page.offers] == [4]


@respx.mock
def test_get_offer_returns_none_when_not_an_affiliate_offer():
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(200, json=_offers_response([])))
    assert _client().get_offer(shop_id=1, item_id=999) is None


def test_sort_type_1_requires_keyword():
    with pytest.raises(ValueError, match="keyword"):
        _client().list_offers(sort_type=1)


@respx.mock
def test_generate_short_link_with_sub_ids():
    route = respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(
        200, json={"data": {"generateShortLink": {"shortLink": "https://s.shopee.vn/abc123"}}}))
    link = _client().generate_short_link("https://shopee.vn/product/1/2", ["vid012", "fb"])
    assert link == "https://s.shopee.vn/abc123"
    body = json.loads(route.calls[0].request.content.decode("utf-8"))
    assert "generateShortLink" in body["query"]
    assert 'subIds: ["vid012", "fb"]' in body["query"]
    assert 'originUrl: "https://shopee.vn/product/1/2"' in body["query"]


def test_generate_short_link_rejects_bad_input():
    client = _client()
    with pytest.raises(ValueError, match="URL Shopee"):
        client.generate_short_link("https://example.com/product/1/2")
    with pytest.raises(ValueError, match="tối đa 5"):
        client.generate_short_link("https://shopee.vn/product/1/2", ["a"] * 6)
    with pytest.raises(ValueError, match="sub_id"):
        client.generate_short_link("https://shopee.vn/product/1/2", ["ok", ""])


@respx.mock
def test_offer_short_link_uses_offer_link():
    route = respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(
        200, json={"data": {"generateShortLink": {"shortLink": "https://s.shopee.vn/xyz"}}}))
    offer = ProductOffer.from_node(_offer_node())
    assert _client().offer_short_link(offer, ["vid001", "tiktok"]) == "https://s.shopee.vn/xyz"
    body = json.loads(route.calls[0].request.content.decode("utf-8"))
    assert "aff=1" in body["query"]  # dùng offer_link chứ không phải product_link


def test_missing_credentials_error_is_clear():
    with pytest.raises(ShopeeCredentialsError, match="SHOPEE_APP_ID"):
        ShopeeAffiliateClient.from_settings(Settings(_env_file=None))
    with pytest.raises(ShopeeCredentialsError, match="SHOPEE_APP_ID"):
        ShopeeAffiliateClient("", SECRET)
    with pytest.raises(ShopeeCredentialsError, match="SHOPEE_SECRET"):
        ShopeeAffiliateClient(APP_ID, None)


@respx.mock
def test_graphql_errors_and_http_errors_raise():
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(
        200, json={"errors": [{"message": "Invalid credential"}]}))
    with pytest.raises(ShopeeApiError, match="Invalid credential"):
        _client().list_offers()
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(500, text="boom"))
    with pytest.raises(ShopeeApiError, match="HTTP 500"):
        _client().list_offers()


@respx.mock
def test_find_candidates_sorted_by_score_desc():
    respx.post(DEFAULT_ENDPOINT).mock(return_value=httpx.Response(200, json=_offers_response([
        _offer_node(item_id=2, sales=100, commission="10.0", rating="4.0"),   # 4000
        _offer_node(item_id=3, sales=1500, commission="12.0", rating="4.8"),  # 86400
        _offer_node(item_id=4, sales=500, commission="20.0", rating="5.0"),   # 50000
    ])))
    top = _client().find_candidates("xay sinh tố", limit=2)
    assert [o.item_id for o in top] == [3, 4]
    assert score_offer(top[0]) == pytest.approx(1500 * 12.0 * 4.8)


def test_offer_to_product_mapping():
    offer = ProductOffer.from_node(_offer_node())
    product = offer.to_product("https://s.shopee.vn/abc123")
    assert (product.name, product.price_vnd, product.commission_pct) == (
        "Máy xay sinh tố mini", 199000, 12.0)
    assert product.affiliate_url == "https://s.shopee.vn/abc123"
    assert product.images == []
    assert any("1.500" in h for h in product.highlights)


@respx.mock
def test_check_connection_uses_tiny_query():
    route = respx.post(DEFAULT_ENDPOINT).mock(
        return_value=httpx.Response(200, json=_offers_response([])))
    assert _client().check_connection() is True
    assert "limit: 1" in json.loads(route.calls[0].request.content.decode("utf-8"))["query"]


def test_from_settings_uses_custom_endpoint():
    client = ShopeeAffiliateClient.from_settings(_settings(shopee_endpoint="https://example.test/graphql"))
    assert client.endpoint == "https://example.test/graphql"
    assert re.match(r"^https://open-api\.affiliate\.shopee\.vn/graphql$",
                    Settings(_env_file=None).shopee_endpoint)
