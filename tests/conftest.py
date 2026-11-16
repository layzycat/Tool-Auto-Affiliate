from pathlib import Path

import pytest

from affvid.models import Product

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def demo_product() -> Product:
    return Product.from_dir(ROOT / "samples" / "product-demo")


@pytest.fixture
def font() -> Path:
    return ROOT / "assets" / "fonts" / "BeVietnamPro-Bold.ttf"


@pytest.fixture
def linh():
    from affvid.persona import load_persona
    return load_persona("linh")


@pytest.fixture
def minh():
    from affvid.persona import load_persona
    return load_persona("minh")
