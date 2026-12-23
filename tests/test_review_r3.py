"""複審 R3 的紅燈測試。期望值皆由複審報告與官方單價手算，不取自程式輸出。"""
import pytest

from conftest import ROOT
from actions.llm import estimate_cost_usd


# ---------- R3：官方單價（2026-12-24 查）；期望值手算 ----------

M = 1_000_000


@pytest.mark.parametrize("model,expected", [
    # Haiku 5.5：0.10 + 0.50
    ("claude-haiku-5-5", 0.6),
    # Opus 4.5～4.8：5 + 25
    ("claude-opus-4-5", 30.0),
    ("claude-opus-4-8-20260101", 30.0),
    # Opus 4／4.1 維持 15 + 75
    ("claude-opus-4-1-20250805", 90.0),
    # gpt-4.1-nano：0.10 + 0.40；gpt-4.1-mini：0.40 + 1.60；gpt-4.1：2 + 8
    ("gpt-4.1-nano", 0.5),
    ("gpt-4.1-mini", 2.0),
    ("gpt-4.1", 10.0),
    # Opus 5.6：4 + 20；Sonnet 5.6：2 + 10
    ("claude-opus-5-6", 24.0),
    ("claude-sonnet-5-6", 12.0),
    ("anthropic/claude-haiku-5-5", 0.6),
])
def test_r3_official_prices(model, expected):
    assert estimate_cost_usd(model, M, M) == pytest.approx(expected)


def test_r3_haiku_small_usage_hand_computed():
    """1000 in × 0.10 + 2000 out × 0.50 = 100 + 1000 = 1100 → 1100 / 1e6 = 0.0011。"""
    assert estimate_cost_usd("claude-haiku-5-5", 1000, 2000) == pytest.approx(0.0011)


def test_r3_pricing_cites_date_and_source():
    source = (ROOT / "actions" / "llm.py").read_text(encoding="utf-8")
    assert "2026-12-24" in source and "官方定價頁" in source


