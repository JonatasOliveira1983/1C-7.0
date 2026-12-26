"""
Suite TDD para o Laya News Sentinel (V236 — Escudo de Noticias System 1).
"""
import os
import sys
import time
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from services.laya_news_sentinel import (
    LayaNewsSentinelService,
    parse_rss_xml,
)


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Crypto Feed</title>
    <item>
      <title>Major Exchange Halts Withdrawals Amid $400M Hack</title>
      <link>https://example.com/news/1</link>
      <description>Users report frozen funds after security breach.</description>
    </item>
    <item>
      <title>Developer Conference Announced for Next Quarter</title>
      <link>https://example.com/news/2</link>
      <description>Community speakers will discuss tooling updates.</description>
    </item>
  </channel>
</rss>
"""


def test_parse_rss_xml_extracts_items_and_strips_html():
    items = parse_rss_xml(SAMPLE_RSS, source="CoinDesk", limit=5)
    assert len(items) == 2
    assert items[0]["source"] == "CoinDesk"
    assert "Halts Withdrawals" in items[0]["title"]
    assert items[0]["link"] == "https://example.com/news/1"
    assert items[0]["id"] != items[1]["id"]


def test_black_swan_headline_triggers_pause_guardrail():
    svc = LayaNewsSentinelService(feeds=[], agent_provider=lambda: None)
    cls = svc.classify_headline(
        "Major Exchange Halts Withdrawals Amid Security Exploit",
        allow_neural=False,
    )
    assert cls["impact"] == "CRITICAL_SHOCK"
    assert cls["black_swan_prob"] >= 0.75

    svc.headlines = [
        {
            "id": "abc1",
            "source": "CoinDesk",
            "title": "Major Exchange Halts Withdrawals Amid Security Exploit",
            "published_ts": time.time(),
            **cls,
        }
    ]
    svc._recompute_risk_state()
    status = svc.get_status()
    assert status["risk_level"] == "BLACK_SWAN_PAUSE"
    assert status["should_pause_new_entries"] is True
    assert status["pause_remaining_sec"] > 0


def test_neutral_headlines_keep_normal_regime():
    svc = LayaNewsSentinelService(feeds=[], agent_provider=lambda: None)
    cls = svc.classify_headline("Annual Blockchain Summit Opens in Lisbon", allow_neural=False)
    assert cls["impact"] == "NEUTRAL_NOISE"

    svc.headlines = [
        {
            "id": "abc2",
            "source": "Decrypt",
            "title": "Annual Blockchain Summit Opens in Lisbon",
            "published_ts": time.time(),
            **cls,
        }
    ]
    svc._recompute_risk_state()
    status = svc.get_status()
    assert status["risk_level"] == "NORMAL"
    assert status["should_pause_new_entries"] is False


def test_laya_neural_agent_prediction_is_used_and_normalized():
    class FakeLayaAgent:
        def predict(self, text, questions):
            assert "impact" in questions
            assert "is_black_swan" in questions
            return {
                "impact": {"label": "BULLISH_CATALYST", "confidence": 0.91},
                "is_black_swan": {"probability": 0.04},
            }

    svc = LayaNewsSentinelService(feeds=[], agent_provider=lambda: FakeLayaAgent())
    cls = svc.classify_headline("Spot Bitcoin ETF sees record inflows", allow_neural=True)
    assert cls["classifier"] == "LAYA_NEURAL_0.4.31"
    assert cls["impact"] == "BULLISH_CATALYST"
    assert cls["confidence"] == 0.91
    assert cls["black_swan_prob"] == 0.04
    assert svc.laya_neural_loaded is True


def test_scan_once_with_mocked_feeds_populates_status():
    class FakeLayaAgent:
        def predict(self, text, questions):
            if "Halts Withdrawals" in text:
                return {
                    "impact": {"label": "CRITICAL_SHOCK", "confidence": 0.94},
                    "is_black_swan": {"probability": 0.92},
                }
            return {
                "impact": {"label": "NEUTRAL_NOISE", "confidence": 0.80},
                "is_black_swan": {"probability": 0.05},
            }

    svc = LayaNewsSentinelService(feeds=[], agent_provider=lambda: FakeLayaAgent())

    async def fake_fetch():
        return parse_rss_xml(SAMPLE_RSS, source="CoinDesk", limit=5)

    svc._fetch_all_feeds = fake_fetch  # type: ignore[method-assign]
    status = asyncio.run(svc.scan_once(allow_neural=True))
    assert status["classifier"] == "LAYA_NEURAL_0.4.31"
    assert status["risk_level"] == "BLACK_SWAN_PAUSE"
    assert status["should_pause_new_entries"] is True
    assert status["counts"]["CRITICAL_SHOCK"] == 1
    assert status["counts"]["NEUTRAL_NOISE"] == 1
