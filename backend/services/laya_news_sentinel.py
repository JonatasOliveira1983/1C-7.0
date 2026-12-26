"""
Laya News Sentinel Service (V236) — Escudo de Notícias Cripto & Macro (System 1)
================================================================================
Usa a biblioteca oficial `laya` (`convaiinnovations/laya-multilingual`) em CPU
para classificar manchetes cripto/macro em tempo real (RSS gratuitos, sem API key)
com inferência determinística (choice + noul) e disparo de alerta/pausa anti-cisne negro.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional

import httpx

logger = logging.getLogger("1CRYPTEN-LAYA-NEWS")

DEFAULT_RSS_FEEDS: List[Dict[str, str]] = [
    {"source": "CoinDesk", "url": "https://www.coindesk.com/arc/outboundfeeds/rss/"},
    {"source": "Cointelegraph", "url": "https://cointelegraph.com/rss"},
    {"source": "Decrypt", "url": "https://decrypt.co/feed"},
]

NEWS_IMPACT_QUESTION: Dict[str, Any] = {
    "type": "choice",
    "instructions": (
        "Classifique o impacto imediato desta manchete no mercado de criptomoedas "
        "e contratos perpetuos (BTC, ETH, altcoins):"
    ),
    "criteria": {
        "CRITICAL_SHOCK": (
            "evento de choque sistemico ou cisne negro: hack de grande exchange, "
            "saques suspensos, falencia, depeg de stablecoin, processo criminal grave "
            "da SEC/DOJ, guerra abrupta ou choque extremo de juros do FED/CPI"
        ),
        "BEARISH_PRESSURE": (
            "noticia negativa relevante para cripto ou macro: saidas fortes de ETF, "
            "inflacao acima do esperado, restricao regulatoria ou liquidacoes em massa"
        ),
        "BULLISH_CATALYST": (
            "noticia positiva relevante: aprovacao de ETF, corte de juros do FED, "
            "adocao institucional, entrada forte de capital ou alivio regulatorio"
        ),
        "NEUTRAL_NOISE": (
            "opiniao, analise rotineira, lancamento menor, entrevista ou ruido sem "
            "choque imediato de liquidez"
        ),
    },
}

NEWS_BLACK_SWAN_QUESTION: Dict[str, Any] = {
    "type": "noul",
    "instructions": (
        "Esta manchete representa um choque extremo ou risco sistemico imediato "
        "que justifica pausar novas ordens alavancadas em cripto por 30 minutos?"
    ),
}

NEWS_QUESTIONS: Dict[str, Any] = {
    "impact": NEWS_IMPACT_QUESTION,
    "is_black_swan": NEWS_BLACK_SWAN_QUESTION,
}

# Pre-filtro deterministico para priorizacao e fallback rapido
_CRITICAL_PATTERNS = [
    r"\b(hacked|hack|exploit|drained)\b.*\b(exchange|binance|okx|coinbase|bybit|tether|usdt|usdc|bridge)\b",
    r"\b(halts?\s+withdrawals?|suspends?\s+withdrawals?|bankruptcy|insolvent|insolvency)\b",
    r"\b(depeg|de-peg|loses?\s+peg)\b.*\b(usdt|usdc|tether|stablecoin)\b",
    r"\b(emergency\s+rate\s+hike|flash\s+crash|sec\s+sues|doj\s+charges|war\s+breaks?\s+out)\b",
]
_BEARISH_PATTERNS = [
    r"\b(cpi\s+hotter|inflation\s+surges|hawkish\s+fed|rate\s+hike|etf\s+outflows?|liquidations?\s+surge|plunge[sd]?|tumbles?|sell-?off|lawsuit|crackdown)\b",
]
_BULLISH_PATTERNS = [
    r"\b(etf\s+approv|rate\s+cut|dovish\s+fed|inflows?\s+surge|institutional\s+adoption|record\s+high|all-time\s+high|breaks?\s+above|rally|rallies)\b",
]


def _headline_id(title: str, link: str) -> str:
    raw = f"{title.strip().lower()}|{link.strip().lower()}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:16]


def _strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", clean).strip()


def parse_rss_xml(xml_text: str, source: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Extrai manchetes de um feed RSS/Atom XML de forma resiliente."""
    items: List[Dict[str, Any]] = []
    if not xml_text or not xml_text.strip():
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    # RSS 2.0 (<channel>/<item>)
    rss_items = root.findall(".//item")
    if rss_items:
        for node in rss_items[:limit]:
            title = _strip_html((node.findtext("title") or "").strip())
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            desc = _strip_html((node.findtext("description") or "").strip())[:240]
            if not title:
                continue
            pub_ts = _parse_pub_ts(pub_raw)
            items.append(
                {
                    "id": _headline_id(title, link),
                    "source": source,
                    "title": title,
                    "summary": desc,
                    "link": link,
                    "published_ts": pub_ts,
                    "published_iso": datetime.fromtimestamp(pub_ts, tz=timezone.utc).isoformat(),
                }
            )
        return items

    # Atom (<entry>)
    ns_entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for node in ns_entries[:limit]:
        title = _strip_html((node.findtext("{http://www.w3.org/2005/Atom}title") or "").strip())
        link_el = node.find("{http://www.w3.org/2005/Atom}link")
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        pub_raw = (
            node.findtext("{http://www.w3.org/2005/Atom}updated")
            or node.findtext("{http://www.w3.org/2005/Atom}published")
            or ""
        ).strip()
        if not title:
            continue
        pub_ts = _parse_pub_ts(pub_raw)
        items.append(
            {
                "id": _headline_id(title, link),
                "source": source,
                "title": title,
                "summary": "",
                "link": link,
                "published_ts": pub_ts,
                "published_iso": datetime.fromtimestamp(pub_ts, tz=timezone.utc).isoformat(),
            }
        )
    return items


def _parse_pub_ts(pub_raw: str) -> float:
    if not pub_raw:
        return time.time()
    try:
        dt = parsedate_to_datetime(pub_raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return time.time()


def _fast_lexicon_classify(text: str) -> Dict[str, Any]:
    """Classificador deterministico rapido (pre-filtro / fallback quando Laya nao esta carregada)."""
    low = (text or "").lower()
    for pat in _CRITICAL_PATTERNS:
        if re.search(pat, low):
            return {
                "impact": "CRITICAL_SHOCK",
                "confidence": 0.88,
                "black_swan_prob": 0.86,
                "classifier": "FAST_LEXICON_FALLBACK",
            }
    for pat in _BEARISH_PATTERNS:
        if re.search(pat, low):
            return {
                "impact": "BEARISH_PRESSURE",
                "confidence": 0.72,
                "black_swan_prob": 0.30,
                "classifier": "FAST_LEXICON_FALLBACK",
            }
    for pat in _BULLISH_PATTERNS:
        if re.search(pat, low):
            return {
                "impact": "BULLISH_CATALYST",
                "confidence": 0.72,
                "black_swan_prob": 0.05,
                "classifier": "FAST_LEXICON_FALLBACK",
            }
    return {
        "impact": "NEUTRAL_NOISE",
        "confidence": 0.65,
        "black_swan_prob": 0.05,
        "classifier": "FAST_LEXICON_FALLBACK",
    }


def _extract_laya_prediction(raw: Any) -> Optional[Dict[str, Any]]:
    """Normaliza a saida do `agent.predict(text, NEWS_QUESTIONS)` da biblioteca `laya`."""
    if not isinstance(raw, dict):
        return None
    impact_obj = raw.get("impact")
    noul_obj = raw.get("is_black_swan")

    impact = "NEUTRAL_NOISE"
    conf = 0.5
    if isinstance(impact_obj, dict):
        impact = str(
            impact_obj.get("label")
            or impact_obj.get("choice")
            or impact_obj.get("prediction")
            or impact_obj.get("value")
            or "NEUTRAL_NOISE"
        ).upper()
        conf = float(impact_obj.get("confidence") or impact_obj.get("score") or impact_obj.get("prob") or 0.5)
    elif isinstance(impact_obj, str):
        impact = impact_obj.upper()
        conf = 0.75

    bs_prob = 0.0
    if isinstance(noul_obj, dict):
        bs_prob = float(noul_obj.get("probability") or noul_obj.get("score") or noul_obj.get("yes") or noul_obj.get("value") or 0.0)
    elif isinstance(noul_obj, (int, float)):
        bs_prob = float(noul_obj)
    elif isinstance(noul_obj, bool):
        bs_prob = 0.85 if noul_obj else 0.05

    if impact not in ("CRITICAL_SHOCK", "BEARISH_PRESSURE", "BULLISH_CATALYST", "NEUTRAL_NOISE"):
        impact = "NEUTRAL_NOISE"

    return {
        "impact": impact,
        "confidence": round(max(0.0, min(1.0, conf)), 4),
        "black_swan_prob": round(max(0.0, min(1.0, bs_prob)), 4),
        "classifier": "LAYA_NEURAL_0.4.31",
    }


class LayaNewsSentinelService:
    """Escudo de Noticias Cripto & Macro alimentado pela Laya System 1."""

    PAUSE_DURATION_SECONDS: int = 1800  # 30 minutos de pausa em Cisne Negro
    MAX_HEADLINES_KEPT: int = 18
    MAX_NEURAL_PER_SCAN: int = 6

    def __init__(
        self,
        feeds: Optional[List[Dict[str, str]]] = None,
        agent_provider: Optional[Callable[[], Any]] = None,
    ) -> None:
        self.feeds = feeds if feeds is not None else list(DEFAULT_RSS_FEEDS)
        self._agent_provider = agent_provider
        self._classified_cache: Dict[str, Dict[str, Any]] = {}
        self.headlines: List[Dict[str, Any]] = []
        self.risk_level: str = "NORMAL"
        self.pause_until_ts: float = 0.0
        self.pause_reason: Optional[str] = None
        self.last_scan_ts: float = 0.0
        self.last_classifier: str = "STANDBY"
        self.last_latency_ms: Optional[float] = None
        self.laya_neural_loaded: bool = False
        self._scan_lock = asyncio.Lock()

    def _resolve_agent(self, allow_load: bool = False) -> Any:
        if self._agent_provider is not None:
            agent = self._agent_provider()
            self.laya_neural_loaded = agent is not None
            return agent
        try:
            from app.services import laya_router_service as lrs
            # Nunca trava o loop de noticias esperando carregamento bloqueante de CPU:
            # usa o agente Laya Neural imediatamente se ja estiver em RAM (READY).
            agent = getattr(lrs, "_agent", None)
            if agent is not None:
                self.laya_neural_loaded = True
                return agent
            if allow_load and lrs._load_status.get("status") == "READY":
                agent = lrs._get_agent()
                self.laya_neural_loaded = agent is not None
                return agent
            self.laya_neural_loaded = False
            return None
        except Exception as exc:
            logger.warning("[LAYA-NEWS] Nao foi possivel resolver agente Laya: %s", exc)
            self.laya_neural_loaded = False
            return None

    def classify_headline(
        self,
        title: str,
        summary: str = "",
        allow_neural: bool = True,
    ) -> Dict[str, Any]:
        """Classifica uma manchete usando Laya Neural (se disponivel) com guardrail deterministico."""
        text = f"{title}. {summary}".strip() if summary else title.strip()
        lex = _fast_lexicon_classify(text)

        if allow_neural:
            agent = self._resolve_agent(allow_load=True)
            if agent is not None:
                t0 = time.perf_counter()
                try:
                    raw = agent.predict(text, NEWS_QUESTIONS)
                    parsed = _extract_laya_prediction(raw)
                    self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    if parsed is not None:
                        # Guardrail hibrido: se o lexico detectou cisne negro explicito (ex: exchange hack),
                        # preserva o alerta maximo mesmo se o zero-shot for conservador.
                        if lex["impact"] == "CRITICAL_SHOCK" and parsed["impact"] != "CRITICAL_SHOCK":
                            parsed["impact"] = "CRITICAL_SHOCK"
                            parsed["black_swan_prob"] = max(parsed["black_swan_prob"], 0.80)
                        return parsed
                except Exception as exc:
                    logger.warning("[LAYA-NEWS] Erro na inferencia Laya Neural: %s", exc)

        return lex

    async def _fetch_all_feeds(self) -> List[Dict[str, Any]]:
        collected: List[Dict[str, Any]] = []
        headers = {"User-Agent": "1Crypten-LayaNewsSentinel/2.36"}
        async with httpx.AsyncClient(timeout=6.0, follow_redirects=True, headers=headers) as client:
            tasks = [self._fetch_single_feed(client, f) for f in self.feeds]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for res in results:
                if isinstance(res, list):
                    collected.extend(res)
        # Deduplica por id e ordena da mais recente para a mais antiga
        seen: Dict[str, Dict[str, Any]] = {}
        for item in collected:
            hid = item["id"]
            if hid not in seen:
                seen[hid] = item
        ordered = sorted(seen.values(), key=lambda x: x.get("published_ts", 0.0), reverse=True)
        return ordered[: self.MAX_HEADLINES_KEPT]

    async def _fetch_single_feed(
        self, client: httpx.AsyncClient, feed: Dict[str, str]
    ) -> List[Dict[str, Any]]:
        try:
            resp = await client.get(feed["url"])
            if resp.status_code == 200:
                return parse_rss_xml(resp.text, source=feed["source"], limit=7)
        except Exception as exc:
            logger.debug("[LAYA-NEWS] Feed %s indisponivel: %s", feed.get("source"), exc)
        return []

    async def scan_once(self, allow_neural: bool = True) -> Dict[str, Any]:
        """Executa um ciclo completo de coleta RSS + classificacao Laya System 1 (Instant-First, zero-deadlock)."""
        async with self._scan_lock:
            t0 = time.perf_counter()
            raw_items = await self._fetch_all_feeds()
            neural_used_count = 0
            classified_list: List[Dict[str, Any]] = []

            for item in raw_items:
                hid = item["id"]
                if hid in self._classified_cache:
                    cls = self._classified_cache[hid]
                else:
                    use_neural_now = allow_neural and (neural_used_count < self.MAX_NEURAL_PER_SCAN)
                    cls = await asyncio.to_thread(
                        self.classify_headline,
                        item["title"],
                        item.get("summary", ""),
                        use_neural_now,
                    )
                    if cls.get("classifier") == "LAYA_NEURAL_0.4.31":
                        neural_used_count += 1
                    self._classified_cache[hid] = cls

                enriched = {**item, **cls}
                classified_list.append(enriched)

            if self.last_latency_ms is None:
                self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            # Mantem cache enxuto
            if len(self._classified_cache) > 120:
                keep_ids = {h["id"] for h in classified_list}
                self._classified_cache = {
                    k: v for k, v in self._classified_cache.items() if k in keep_ids
                }

            self.headlines = classified_list
            self.last_scan_ts = time.time()
            self._recompute_risk_state()
            return self.get_status()

    def _recompute_risk_state(self) -> None:
        now = time.time()
        recent_window = now - 6 * 3600  # manchetes das ultimas 6h para avaliacao de risco
        critical_hits = [
            h
            for h in self.headlines
            if h.get("published_ts", 0) >= recent_window
            and (
                (h.get("impact") == "CRITICAL_SHOCK" and float(h.get("confidence", 0)) >= 0.72)
                or float(h.get("black_swan_prob", 0)) >= 0.75
            )
        ]
        bearish_hits = [
            h
            for h in self.headlines
            if h.get("published_ts", 0) >= recent_window
            and h.get("impact") == "BEARISH_PRESSURE"
        ]

        classifiers = {h.get("classifier") for h in self.headlines if h.get("classifier")}
        if "LAYA_NEURAL_0.4.31" in classifiers:
            self.last_classifier = "LAYA_NEURAL_0.4.31"
        elif classifiers:
            self.last_classifier = next(iter(classifiers))
        else:
            self.last_classifier = "STANDBY"

        if critical_hits:
            top = critical_hits[0]
            self.risk_level = "BLACK_SWAN_PAUSE"
            self.pause_until_ts = max(self.pause_until_ts, now + self.PAUSE_DURATION_SECONDS)
            self.pause_reason = f"[{top.get('source')}] {top.get('title')}"
        elif now < self.pause_until_ts:
            self.risk_level = "BLACK_SWAN_PAUSE"
        elif len(bearish_hits) >= 2:
            self.risk_level = "ALERTA"
            self.pause_reason = f"{len(bearish_hits)} manchetes de pressao baixista nas ultimas 6h"
        else:
            self.risk_level = "NORMAL"
            self.pause_reason = None

    def should_pause_new_entries(self) -> bool:
        return time.time() < self.pause_until_ts or self.risk_level == "BLACK_SWAN_PAUSE"

    def get_status(self) -> Dict[str, Any]:
        now = time.time()
        pause_rem = max(0, int(self.pause_until_ts - now))
        counts = {
            "CRITICAL_SHOCK": 0,
            "BEARISH_PRESSURE": 0,
            "BULLISH_CATALYST": 0,
            "NEUTRAL_NOISE": 0,
        }
        for h in self.headlines:
            imp = h.get("impact", "NEUTRAL_NOISE")
            if imp in counts:
                counts[imp] += 1

        return {
            "engine": "Laya News Sentinel (System 1)",
            "risk_level": self.risk_level,
            "should_pause_new_entries": self.should_pause_new_entries(),
            "pause_remaining_sec": pause_rem,
            "pause_reason": self.pause_reason,
            "classifier": self.last_classifier,
            "laya_neural_loaded": self.laya_neural_loaded,
            "last_latency_ms": self.last_latency_ms,
            "last_scan_ts": self.last_scan_ts,
            "last_scan_iso": (
                datetime.fromtimestamp(self.last_scan_ts, tz=timezone.utc).isoformat()
                if self.last_scan_ts > 0
                else None
            ),
            "counts": counts,
            "headlines": self.headlines[:15],
        }


laya_news_sentinel = LayaNewsSentinelService()
