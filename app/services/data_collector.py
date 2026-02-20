"""
Data collection service for QBR Market Updates.

Gathers ocean freight market intelligence from public web sources:
- Freight rate indices (Freightos Baltic Index)
- Red Sea / Suez Canal situation updates
- Carrier fleet capacity and news
- Schedule reliability data
- Trade flow trends
- Port congestion updates
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime
from typing import Optional


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}

TIMEOUT = 15


def _fetch_page(url: str) -> Optional[str]:
    """Fetch a web page and return its HTML content."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        print(f"[data_collector] Failed to fetch {url}: {e}")
        return None


def _extract_text(html: str, max_chars: int = 8000) -> str:
    """Extract readable text from HTML, truncated to max_chars."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    return text[:max_chars]


# ---------------------------------------------------------------------------
# Individual data source collectors
# ---------------------------------------------------------------------------

def collect_freightos_index() -> dict:
    """Collect Freightos Baltic Index (FBX) data from public page."""
    url = "https://fbx.freightos.com/"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Freightos FBX", "status": "failed", "data": None}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Freightos FBX",
        "status": "ok",
        "url": url,
        "data": text,
    }


def collect_drewry_wci() -> dict:
    """Collect Drewry World Container Index summary."""
    url = "https://www.drewry.co.uk/supply-chain-advisors/supply-chain-expertise/world-container-index-assessed-by-drewry"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Drewry WCI", "status": "failed", "data": None}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Drewry WCI",
        "status": "ok",
        "url": url,
        "data": text,
    }


def collect_red_sea_updates() -> dict:
    """Collect Red Sea / Suez Canal situation updates from multiple sources."""
    sources_text = []

    # Try The Loadstar (freight news)
    url1 = "https://theloadstar.com/?s=red+sea"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("The Loadstar", _extract_text(html1, 3000)))

    # Try Splash247 (maritime news)
    url2 = "https://splash247.com/?s=red+sea+suez"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("Splash247", _extract_text(html2, 3000)))

    # Try gcaptain
    url3 = "https://gcaptain.com/?s=red+sea"
    html3 = _fetch_page(url3)
    if html3:
        sources_text.append(("gCaptain", _extract_text(html3, 3000)))

    if not sources_text:
        return {"source": "Red Sea Updates", "status": "failed", "data": None}

    combined = "\n\n---\n\n".join(
        f"[{name}]\n{text}" for name, text in sources_text
    )
    return {
        "source": "Red Sea Updates",
        "status": "ok",
        "data": combined,
    }


def collect_carrier_news() -> dict:
    """Collect major carrier fleet and capacity news."""
    sources_text = []

    # Alphaliner top 100
    url1 = "https://alphaliner.axsmarine.com/PublicTop100/"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("Alphaliner Top 100", _extract_text(html1, 4000)))

    # Container News
    url2 = "https://container-news.com/category/shipping-lines/"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("Container News", _extract_text(html2, 3000)))

    if not sources_text:
        return {"source": "Carrier News", "status": "failed", "data": None}

    combined = "\n\n---\n\n".join(
        f"[{name}]\n{text}" for name, text in sources_text
    )
    return {
        "source": "Carrier News",
        "status": "ok",
        "data": combined,
    }


def collect_schedule_reliability() -> dict:
    """Collect schedule reliability data."""
    # Sea-Intelligence publishes monthly Global Liner Performance reports
    url = "https://www.sea-intelligence.com/press-room"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Schedule Reliability", "status": "failed", "data": None}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Schedule Reliability (Sea-Intelligence)",
        "status": "ok",
        "url": url,
        "data": text,
    }


def collect_port_congestion() -> dict:
    """Collect port congestion and equipment availability updates."""
    sources_text = []

    url1 = "https://theloadstar.com/?s=port+congestion"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("The Loadstar - Congestion", _extract_text(html1, 3000)))

    url2 = "https://gcaptain.com/?s=port+congestion+container"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("gCaptain - Congestion", _extract_text(html2, 3000)))

    if not sources_text:
        return {"source": "Port Congestion", "status": "failed", "data": None}

    combined = "\n\n---\n\n".join(
        f"[{name}]\n{text}" for name, text in sources_text
    )
    return {
        "source": "Port Congestion",
        "status": "ok",
        "data": combined,
    }


def collect_trade_flow_data() -> dict:
    """Collect trade flow / tariff impact data."""
    sources_text = []

    url1 = "https://theloadstar.com/?s=US+tariff+trade+flow"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("The Loadstar - Trade", _extract_text(html1, 3000)))

    url2 = "https://www.freightwaves.com/news/tag/ocean"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("FreightWaves Ocean", _extract_text(html2, 3000)))

    if not sources_text:
        return {"source": "Trade Flows", "status": "failed", "data": None}

    combined = "\n\n---\n\n".join(
        f"[{name}]\n{text}" for name, text in sources_text
    )
    return {
        "source": "Trade Flows",
        "status": "ok",
        "data": combined,
    }


def collect_client_info(client_name: str) -> dict:
    """Collect basic client info from Wikipedia and web search."""
    # Try Wikipedia
    wiki_url = f"https://en.wikipedia.org/wiki/{client_name.replace(' ', '_')}"
    html = _fetch_page(wiki_url)
    if html:
        text = _extract_text(html, max_chars=4000)
        return {
            "source": f"Wikipedia - {client_name}",
            "status": "ok",
            "url": wiki_url,
            "data": text,
        }

    return {
        "source": f"Client Info - {client_name}",
        "status": "failed",
        "data": None,
    }


def collect_all(client_name: str = "", trade_lanes: str = "") -> dict:
    """Run all collectors and return aggregated results.

    Returns dict with:
        - collected_at: timestamp
        - client_name, trade_lanes: inputs
        - sources: list of collector results
        - summary: counts of successful / failed sources
    """
    collectors = [
        ("freightos_index", collect_freightos_index),
        ("drewry_wci", collect_drewry_wci),
        ("red_sea", collect_red_sea_updates),
        ("carrier_news", collect_carrier_news),
        ("schedule_reliability", collect_schedule_reliability),
        ("port_congestion", collect_port_congestion),
        ("trade_flows", collect_trade_flow_data),
    ]

    if client_name:
        collectors.append(("client_info", lambda: collect_client_info(client_name)))

    sources = {}
    for key, fn in collectors:
        sources[key] = fn()

    ok_count = sum(1 for s in sources.values() if s["status"] == "ok")
    fail_count = sum(1 for s in sources.values() if s["status"] == "failed")

    return {
        "collected_at": datetime.utcnow().isoformat(),
        "client_name": client_name,
        "trade_lanes": trade_lanes,
        "sources": sources,
        "summary": {
            "total": len(sources),
            "ok": ok_count,
            "failed": fail_count,
        },
    }
