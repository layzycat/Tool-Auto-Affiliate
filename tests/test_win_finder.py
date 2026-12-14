"""Test WIN Finder — chấm điểm và gom ứng viên, không gọi mạng thật."""
import pytest

from affvid.addlivetag import AddlivetagApiError, MarketProduct, MarketResult
from affvid.win_finder import KOL_KEYWORDS, find_winners, passes_filters, score_products


def _product(item_id=1, price=200_000, sold=1000, revenue=200_000_000,
             growth=5.0, days=30, commission=0.10, rating=4.9, name="SP"):
    return MarketProduct(item_id=item_id, shop_id=1, product_name=name,
                         shop_name="Shop", price_vnd=price, sold_30d=sold,
                         revenue_30d_vnd=revenue, growth=growth,
                         days_tracked=days, commission_rate=commission,
                         rating=rating,
                         product_link=f"https://shopee.vn/product/1/{item_id}")


def test_hard_filters():
    assert passes_filters(_product())
    assert not passes_filters(_product(commission=0.04))   # hoa hồng < 5%
    assert not passes_filters(_product(rating=4.4))
    assert not passes_filters(_product(price=30_000))      # dưới khoảng video
    assert not passes_filters(_product(price=600_000))     # trên khoảng video
    assert not passes_filters(_product(days=7))            # lịch sử quá ngắn
    assert not passes_filters(_product(sold=0))


def test_score_products_ranks_stronger_product_first():
    strong = _product(item_id=1, sold=5000, growth=9.0, commission=0.15, name="Mạnh")
    weak = _product(item_id=2, sold=50, growth=0.5, commission=0.05,
                    revenue=5_000_000, rating=4.5, name="Yếu")
    ranked = score_products([weak, strong])
    assert [p.product_name for p, _ in ranked] == ["Mạnh", "Yếu"]
    assert ranked[0][1] > ranked[1][1]
    assert 0 <= ranked[1][1] <= ranked[0][1] <= 100


def test_score_products_empty_when_all_filtered():
    assert score_products([_product(commission=0.01)]) == []
    assert score_products([]) == []


class _FakeClient:
    """Client giả: trả dữ liệu cố định theo từ khoá, một từ khoá cố tình lỗi."""

    def __init__(self, by_keyword):
        self.by_keyword = by_keyword

    def market_search(self, keyword, limit=100, sort="growth"):
        if keyword not in self.by_keyword:
            raise AddlivetagApiError("addlivetag: HTTP 503 busy")
        return MarketResult(keyword=keyword, products=self.by_keyword[keyword])


def test_find_winners_aggregates_dedupes_and_reports_errors():
    shared = _product(item_id=1, name="Chung")
    client = _FakeClient({
        "sạc dự phòng": [shared, _product(item_id=2, sold=100, name="Riêng")],
        "cáp sạc nhanh": [shared],  # trùng sản phẩm ở từ khoá khác → chỉ lấy một lần
    })
    candidates, errors = find_winners(
        client, keywords=["sạc dự phòng", "cáp sạc nhanh", "từ khoá lỗi"], top_n=10)
    assert [c.product.item_id for c in candidates] == [1, 2]
    assert set(errors) == {"từ khoá lỗi"}
    assert candidates[0].keyword == "sạc dự phòng"


def test_find_winners_kol_keyword_sets():
    assert set(KOL_KEYWORDS) == {"linh", "minh"}
    client = _FakeClient({kw: [_product()] for kw in KOL_KEYWORDS["minh"]})
    candidates, errors = find_winners(client, kol="minh", top_n=3)
    assert errors == {}
    assert len(candidates) == 1  # cùng một sản phẩm ở mọi từ khoá → dedupe còn 1
    assert candidates[0].kol == "minh"


def test_find_winners_rejects_unknown_kol():
    with pytest.raises(ValueError, match="kol"):
        find_winners(_FakeClient({}), kol="khong-co")


class _LinkClient(_FakeClient):
    """Client giả có product_data: gắn link, một item cố tình lỗi."""

    def __init__(self, by_keyword, fail_item_ids=(), no_link_item_ids=()):
        super().__init__(by_keyword)
        self.fail_item_ids = set(fail_item_ids)
        self.no_link_item_ids = set(no_link_item_ids)
        self.link_calls = []

    def product_data(self, item_id, affiliate_id=None, sub_id=None):
        from affvid.addlivetag import ProductData
        self.link_calls.append((item_id, affiliate_id, sub_id))
        if item_id in self.fail_item_ids:
            raise AddlivetagApiError("addlivetag: HTTP 503 busy")
        aff = None if item_id in self.no_link_item_ids else (
            f"https://s.shopee.vn/an_redir?affiliate_id={affiliate_id}&sub_id={sub_id}")
        return ProductData(item_id=item_id, affiliate_id=affiliate_id,
                           sub_id=sub_id, aff_link=aff)


def test_find_winners_attaches_affiliate_links_with_sub_id():
    from datetime import date
    client = _LinkClient({"sạc dự phòng": [
        _product(item_id=1, sold=5000, name="Mạnh"),
        _product(item_id=2, sold=100, name="Yếu")]})
    candidates, errors = find_winners(
        client, keywords=["sạc dự phòng"], kol="minh", top_n=10,
        affiliate_id="12345678901", link_date=date(2026, 12, 11))
    assert errors == {}
    assert candidates[0].sub_id == "minh-winfinder-20261211-1"
    assert candidates[1].sub_id == "minh-winfinder-20261211-2"
    assert "affiliate_id=12345678901" in candidates[0].aff_link
    assert candidates[0].link_error is None
    assert client.link_calls[0] == (1, "12345678901", "minh-winfinder-20261211-1")


def test_find_winners_link_failure_is_not_fatal():
    client = _LinkClient(
        {"sạc dự phòng": [_product(item_id=1, sold=5000, name="Lỗi link"),
                          _product(item_id=2, sold=100, name="Không link")]},
        fail_item_ids={1}, no_link_item_ids={2})
    candidates, _ = find_winners(client, keywords=["sạc dự phòng"],
                                 affiliate_id="12345678901")
    assert len(candidates) == 2  # ứng viên vẫn trả về
    assert candidates[0].aff_link is None
    assert "503" in candidates[0].link_error
    assert candidates[1].aff_link is None
    assert "affLink" in candidates[1].link_error


def test_find_winners_no_affiliate_id_no_link_calls():
    client = _LinkClient({"sạc dự phòng": [_product(item_id=1)]})
    candidates, _ = find_winners(client, keywords=["sạc dự phòng"])
    assert candidates[0].aff_link is None
    assert client.link_calls == []
    # Có ID nhưng tắt gắn link thì cũng không gọi.
    candidates, _ = find_winners(client, keywords=["sạc dự phòng"],
                                 affiliate_id="12345678901", attach_links=False)
    assert candidates[0].aff_link is None
    assert client.link_calls == []
