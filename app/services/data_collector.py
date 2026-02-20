"""
Data collection service for QBR Market Updates.

Gathers ocean freight market intelligence from public web sources:
- Freight rate indices (Freightos Baltic Index, Drewry WCI)
- Red Sea / Suez Canal situation updates
- Carrier fleet capacity and news
- Schedule reliability data
- Trade flow trends and tariff impacts
- Port congestion updates

Client-specific intelligence:
- ImportGenius US import records (public bill of lading data)
- Client company website
- Wikipedia company profile
- SEC Edgar earnings filings
- Google News recent articles
"""

import re
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from typing import Optional
from urllib.parse import quote_plus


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
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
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


def _extract_links_with_text(html: str, max_items: int = 20) -> list[dict]:
    """Extract links with their anchor text from HTML."""
    soup = BeautifulSoup(html, "lxml")
    results = []
    for a in soup.find_all("a", href=True):
        text = a.get_text(strip=True)
        if text and len(text) > 10:
            results.append({"text": text, "href": a["href"]})
            if len(results) >= max_items:
                break
    return results


# ===========================================================================
# MARKET DATA COLLECTORS
# ===========================================================================

def collect_freightos_index() -> dict:
    """Collect Freightos Baltic Index (FBX) data from public page."""
    url = "https://fbx.freightos.com/"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Freightos FBX", "status": "failed", "data": None, "category": "market"}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Freightos FBX",
        "status": "ok",
        "url": url,
        "data": text,
        "category": "market",
    }


def collect_drewry_wci() -> dict:
    """Collect Drewry World Container Index summary."""
    url = "https://www.drewry.co.uk/supply-chain-advisors/supply-chain-expertise/world-container-index-assessed-by-drewry"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Drewry WCI", "status": "failed", "data": None, "category": "market"}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Drewry WCI",
        "status": "ok",
        "url": url,
        "data": text,
        "category": "market",
    }


def collect_red_sea_updates() -> dict:
    """Collect Red Sea / Suez Canal situation updates from multiple sources."""
    sources_text = []

    url1 = "https://theloadstar.com/?s=red+sea"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("The Loadstar", _extract_text(html1, 3000)))

    url2 = "https://splash247.com/?s=red+sea+suez"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("Splash247", _extract_text(html2, 3000)))

    url3 = "https://gcaptain.com/?s=red+sea"
    html3 = _fetch_page(url3)
    if html3:
        sources_text.append(("gCaptain", _extract_text(html3, 3000)))

    if not sources_text:
        return {"source": "Red Sea Updates", "status": "failed", "data": None, "category": "market"}

    combined = "\n\n---\n\n".join(f"[{name}]\n{text}" for name, text in sources_text)
    return {
        "source": "Red Sea Updates",
        "status": "ok",
        "data": combined,
        "category": "market",
    }


def collect_carrier_news() -> dict:
    """Collect major carrier fleet and capacity news."""
    sources_text = []

    url1 = "https://alphaliner.axsmarine.com/PublicTop100/"
    html1 = _fetch_page(url1)
    if html1:
        sources_text.append(("Alphaliner Top 100", _extract_text(html1, 4000)))

    url2 = "https://container-news.com/category/shipping-lines/"
    html2 = _fetch_page(url2)
    if html2:
        sources_text.append(("Container News", _extract_text(html2, 3000)))

    if not sources_text:
        return {"source": "Carrier News", "status": "failed", "data": None, "category": "market"}

    combined = "\n\n---\n\n".join(f"[{name}]\n{text}" for name, text in sources_text)
    return {
        "source": "Carrier News",
        "status": "ok",
        "data": combined,
        "category": "market",
    }


def collect_schedule_reliability() -> dict:
    """Collect schedule reliability data."""
    url = "https://www.sea-intelligence.com/press-room"
    html = _fetch_page(url)
    if html is None:
        return {"source": "Schedule Reliability", "status": "failed", "data": None, "category": "market"}

    text = _extract_text(html, max_chars=4000)
    return {
        "source": "Schedule Reliability (Sea-Intelligence)",
        "status": "ok",
        "url": url,
        "data": text,
        "category": "market",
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
        return {"source": "Port Congestion", "status": "failed", "data": None, "category": "market"}

    combined = "\n\n---\n\n".join(f"[{name}]\n{text}" for name, text in sources_text)
    return {
        "source": "Port Congestion",
        "status": "ok",
        "data": combined,
        "category": "market",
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
        return {"source": "Trade Flows", "status": "failed", "data": None, "category": "market"}

    combined = "\n\n---\n\n".join(f"[{name}]\n{text}" for name, text in sources_text)
    return {
        "source": "Trade Flows",
        "status": "ok",
        "data": combined,
        "category": "market",
    }


# ===========================================================================
# CLIENT-SPECIFIC COLLECTORS
# ===========================================================================

def collect_importgenius(client_name: str) -> dict:
    """Collect US import records from ImportGenius for the client.

    ImportGenius provides public bill of lading data: shipment counts,
    origin countries, ports, suppliers, container volumes.
    """
    encoded = quote_plus(client_name)
    url = f"https://www.importgenius.com/importers/{encoded.lower().replace('+', '-')}"
    html = _fetch_page(url)

    if html is None:
        # Try search page as fallback
        search_url = f"https://www.importgenius.com/search?q={encoded}&type=importers"
        html = _fetch_page(search_url)
        if html is None:
            return {
                "source": f"ImportGenius - {client_name}",
                "status": "failed",
                "data": None,
                "category": "client_trade",
            }

    text = _extract_text(html, max_chars=6000)

    # Also try to extract structured data (shipment counts, ports, etc.)
    soup = BeautifulSoup(html, "lxml")
    tables = soup.find_all("table")
    table_text = ""
    for table in tables[:3]:
        rows = table.find_all("tr")
        for row in rows[:20]:
            cells = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
            if cells:
                table_text += " | ".join(cells) + "\n"
        table_text += "\n"

    combined = text
    if table_text:
        combined += "\n\n--- Structured Data ---\n" + table_text

    return {
        "source": f"ImportGenius - {client_name}",
        "status": "ok",
        "url": url,
        "data": combined,
        "category": "client_trade",
    }


def collect_client_website(client_name: str) -> dict:
    """Find and scrape the client's company website (About/Company page)."""
    # Try common patterns
    clean_name = re.sub(r'[^a-zA-Z0-9]', '', client_name).lower()
    urls_to_try = [
        f"https://www.{clean_name}.com",
        f"https://www.{clean_name}.com/about",
        f"https://www.{clean_name}.com/company",
        f"https://www.{clean_name}.com/about-us",
    ]

    for url in urls_to_try:
        html = _fetch_page(url)
        if html:
            text = _extract_text(html, max_chars=5000)
            # Check if we got meaningful content (not a parked domain)
            if len(text) > 200:
                return {
                    "source": f"Client Website - {client_name}",
                    "status": "ok",
                    "url": url,
                    "data": text,
                    "category": "client_profile",
                }

    return {
        "source": f"Client Website - {client_name}",
        "status": "failed",
        "data": None,
        "category": "client_profile",
    }


def collect_wikipedia(client_name: str) -> dict:
    """Collect company profile from Wikipedia."""
    encoded = client_name.replace(" ", "_")
    url = f"https://en.wikipedia.org/wiki/{encoded}"
    html = _fetch_page(url)

    if html is None:
        # Try with common suffixes
        for suffix in ["_(company)", "_(brand)", ""]:
            alt_url = f"https://en.wikipedia.org/wiki/{encoded}{suffix}"
            html = _fetch_page(alt_url)
            if html:
                url = alt_url
                break

    if html is None:
        return {
            "source": f"Wikipedia - {client_name}",
            "status": "failed",
            "data": None,
            "category": "client_profile",
        }

    text = _extract_text(html, max_chars=5000)
    return {
        "source": f"Wikipedia - {client_name}",
        "status": "ok",
        "url": url,
        "data": text,
        "category": "client_profile",
    }


def collect_sec_edgar(client_name: str) -> dict:
    """Search SEC Edgar for recent earnings filings (10-K, 10-Q, 8-K).

    Works for US-listed companies. For foreign companies (like Fluidra on BME),
    this will gracefully fail.
    """
    encoded = quote_plus(client_name)
    search_url = f"https://efts.sec.gov/LATEST/search-index?q=%22{encoded}%22&dateRange=custom&startdt=2024-01-01&forms=10-K,10-Q,8-K"
    # Use the EDGAR full-text search API
    url = f"https://efts.sec.gov/LATEST/search-index?q=%22{encoded}%22&forms=10-K,10-Q,8-K&dateRange=custom&startdt=2024-06-01"

    # Try EDGAR company search instead
    company_url = f"https://www.sec.gov/cgi-bin/browse-edgar?company={encoded}&CIK=&type=10-K&dateb=&owner=include&count=5&search_text=&action=getcompany"
    html = _fetch_page(company_url)
    if html is None:
        return {
            "source": f"SEC Edgar - {client_name}",
            "status": "failed",
            "data": None,
            "category": "client_financials",
        }

    text = _extract_text(html, max_chars=4000)
    links = _extract_links_with_text(html, max_items=10)
    link_text = "\n".join(f"- {l['text']}: {l['href']}" for l in links)

    return {
        "source": f"SEC Edgar - {client_name}",
        "status": "ok",
        "url": company_url,
        "data": text + "\n\n--- Filings ---\n" + link_text,
        "category": "client_financials",
    }


def collect_google_news(client_name: str) -> dict:
    """Collect recent news articles about the client from Google News RSS."""
    encoded = quote_plus(f"{client_name} shipping logistics supply chain")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()
        xml = resp.text

        soup = BeautifulSoup(xml, "lxml-xml")
        items = soup.find_all("item")

        articles = []
        for item in items[:10]:
            title = item.find("title")
            pub_date = item.find("pubDate")
            source = item.find("source")
            articles.append({
                "title": title.text if title else "",
                "date": pub_date.text if pub_date else "",
                "source": source.text if source else "",
            })

        if not articles:
            return {
                "source": f"Google News - {client_name}",
                "status": "failed",
                "data": None,
                "category": "client_news",
            }

        text = "\n".join(
            f"[{a['date']}] ({a['source']}) {a['title']}"
            for a in articles
        )

        return {
            "source": f"Google News - {client_name}",
            "status": "ok",
            "url": f"https://news.google.com/search?q={encoded}",
            "data": text,
            "category": "client_news",
        }
    except Exception as e:
        print(f"[data_collector] Google News failed: {e}")
        return {
            "source": f"Google News - {client_name}",
            "status": "failed",
            "data": None,
            "category": "client_news",
        }


def collect_client_earnings_news(client_name: str) -> dict:
    """Collect recent earnings/financial news about the client."""
    encoded = quote_plus(f"{client_name} earnings revenue quarterly results")
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml-xml")
        items = soup.find_all("item")

        articles = []
        for item in items[:8]:
            title = item.find("title")
            pub_date = item.find("pubDate")
            source = item.find("source")
            articles.append({
                "title": title.text if title else "",
                "date": pub_date.text if pub_date else "",
                "source": source.text if source else "",
            })

        if not articles:
            return {
                "source": f"Earnings News - {client_name}",
                "status": "failed",
                "data": None,
                "category": "client_financials",
            }

        text = "\n".join(
            f"[{a['date']}] ({a['source']}) {a['title']}"
            for a in articles
        )

        return {
            "source": f"Earnings News - {client_name}",
            "status": "ok",
            "data": text,
            "category": "client_financials",
        }
    except Exception as e:
        print(f"[data_collector] Earnings news failed: {e}")
        return {
            "source": f"Earnings News - {client_name}",
            "status": "failed",
            "data": None,
            "category": "client_financials",
        }


# ===========================================================================
# MAIN COLLECTION ORCHESTRATOR
# ===========================================================================

def collect_all(client_name: str = "", trade_lanes: str = "") -> dict:
    """Run all collectors and return aggregated results.

    Returns dict with:
        - collected_at: timestamp
        - client_name, trade_lanes: inputs
        - sources: dict of collector results keyed by name
        - summary: counts of successful / failed sources by category
    """
    # Market data collectors (always run)
    collectors = [
        ("freightos_index", collect_freightos_index),
        ("drewry_wci", collect_drewry_wci),
        ("red_sea", collect_red_sea_updates),
        ("carrier_news", collect_carrier_news),
        ("schedule_reliability", collect_schedule_reliability),
        ("port_congestion", collect_port_congestion),
        ("trade_flows", collect_trade_flow_data),
    ]

    # Client-specific collectors (run when client name provided)
    if client_name:
        collectors.extend([
            ("importgenius", lambda: collect_importgenius(client_name)),
            ("client_website", lambda: collect_client_website(client_name)),
            ("wikipedia", lambda: collect_wikipedia(client_name)),
            ("sec_edgar", lambda: collect_sec_edgar(client_name)),
            ("google_news", lambda: collect_google_news(client_name)),
            ("earnings_news", lambda: collect_client_earnings_news(client_name)),
        ])

    sources = {}
    for key, fn in collectors:
        print(f"[data_collector] Collecting: {key}...")
        sources[key] = fn()
        print(f"[data_collector]   -> {sources[key]['status']}")

    # Summary by category
    ok_count = sum(1 for s in sources.values() if s["status"] == "ok")
    fail_count = sum(1 for s in sources.values() if s["status"] == "failed")

    categories = {}
    for s in sources.values():
        cat = s.get("category", "other")
        if cat not in categories:
            categories[cat] = {"ok": 0, "failed": 0}
        categories[cat][s["status"]] = categories[cat].get(s["status"], 0) + 1

    return {
        "collected_at": datetime.utcnow().isoformat(),
        "client_name": client_name,
        "trade_lanes": trade_lanes,
        "sources": sources,
        "summary": {
            "total": len(sources),
            "ok": ok_count,
            "failed": fail_count,
            "categories": categories,
        },
    }
