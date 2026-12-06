"""Dictionary loading and the small text detectors."""

from __future__ import annotations

import pytest

from app.errors import ErrorCode, PrefillError
from app.taxonomy import contact_hits, load_taxonomy, money_hits, tags_in_text


def test_dictionary_has_the_eight_categories(taxonomy):
    assert len(taxonomy.category_keys()) == 8
    assert taxonomy.category_keys()[-1] == "other"
    assert len(taxonomy.tag_names()) >= 20


def test_labels_resolve(taxonomy):
    assert taxonomy.category_label("supply_chain") == "供应链与渠道"
    assert taxonomy.category_label("unknown") == "unknown"


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(PrefillError) as error:
        load_taxonomy(tmp_path / "absent.yaml")
    assert error.value.code is ErrorCode.TAXONOMY_NOT_FOUND


def test_broken_yaml_is_reported(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text("categories: [\n", encoding="utf-8")
    with pytest.raises(PrefillError) as error:
        load_taxonomy(path)
    assert error.value.code is ErrorCode.CONFIG_INVALID


def test_dictionary_without_other_category_is_refused(tmp_path):
    path = tmp_path / "taxonomy.yaml"
    path.write_text(
        "categories:\n  - key: digital\n    label: 数字化\n    keywords: [系统]\n"
        "tags:\n  软件与SaaS: [SaaS]\n",
        encoding="utf-8",
    )
    with pytest.raises(PrefillError) as error:
        load_taxonomy(path)
    assert error.value.code is ErrorCode.CONFIG_INVALID


def test_contact_detector_finds_each_kind():
    text = "电话13800138000，座机010-12345678，邮箱a.b@example.com，微信：abcde123，QQ 123456789"
    kinds = {hit["kind"] for hit in contact_hits(text)}
    assert kinds == {"mobile", "landline", "email", "wechat", "qq"}


def test_contact_detector_ignores_ordinary_numbers():
    assert contact_hits("我们有 12 家门店，覆盖 3 个城市") == []


def test_money_detector_returns_the_written_amount():
    assert money_hits("预算 50 万元，单价 3.5 元") == ["50 万元", "3.5 元"]


def test_tag_extraction_prefers_more_specific_matches(taxonomy):
    tags = tags_in_text("冷链仓储与餐饮连锁门店的配送", taxonomy)
    assert "物流仓储" in tags
    assert "餐饮连锁" in tags
    assert len(tags) <= 5
