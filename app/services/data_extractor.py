"""
Deterministic data extraction layer for QBR Market Updates.

Parses raw scraped web data using regex/heuristics to extract real numbers,
which are then used in both content generation and slide chart data.

Each extraction function returns a dict with:
- Extracted values (strings or numbers)
- A 'confidence' flag ('high', 'medium', 'low', 'none')

When extraction fails, values default to None so downstream code
can show "N/A" or "Data pending" instead of fake numbers.
"""

import re
from typing import Optional


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def _get_source_data(sources: dict, key: str) -> Optional[str]:
    """Safely get the text data for a given source key."""
    src = sources.get(key, {})
    if src.get("status") == "ok" and src.get("data"):
        return src["data"]
    return None


def _find_percentages(text: str, near_keyword: str = "", window: int = 300) -> list[float]:
    """Find percentage values in text, optionally near a keyword."""
    if near_keyword:
        # Find all occurrences of the keyword and extract percentages nearby
        results = []
        pattern = re.compile(re.escape(near_keyword), re.IGNORECASE)
        for match in pattern.finditer(text):
            start = max(0, match.start() - window)
            end = min(len(text), match.end() + window)
            snippet = text[start:end]
            pcts = re.findall(r'[-+]?\d+\.?\d*\s*%', snippet)
            for p in pcts:
                try:
                    results.append(float(p.replace('%', '').strip()))
                except ValueError:
                    pass
        return results
    else:
        pcts = re.findall(r'[-+]?\d+\.?\d*\s*%', text)
        results = []
        for p in pcts:
            try:
                results.append(float(p.replace('%', '').strip()))
            except ValueError:
                pass
        return results


def _find_dollar_values(text: str, near_keyword: str = "", window: int = 300) -> list[float]:
    """Find dollar values in text, optionally near a keyword."""
    if near_keyword:
        results = []
        pattern = re.compile(re.escape(near_keyword), re.IGNORECASE)
        for match in pattern.finditer(text):
            start = max(0, match.start() - window)
            end = min(len(text), match.end() + window)
            snippet = text[start:end]
            vals = re.findall(r'\$\s*([\d,]+\.?\d*)', snippet)
            for v in vals:
                try:
                    results.append(float(v.replace(',', '')))
                except ValueError:
                    pass
        return results
    else:
        vals = re.findall(r'\$\s*([\d,]+\.?\d*)', text)
        results = []
        for v in vals:
            try:
                results.append(float(v.replace(',', '')))
            except ValueError:
                pass
        return results


def _find_number_near_keyword(text: str, keyword: str, window: int = 200) -> Optional[float]:
    """Find the first number near a keyword."""
    pattern = re.compile(re.escape(keyword), re.IGNORECASE)
    for match in pattern.finditer(text):
        start = max(0, match.start() - window)
        end = min(len(text), match.end() + window)
        snippet = text[start:end]
        nums = re.findall(r'[\d,]+\.?\d*', snippet)
        for n in nums:
            try:
                val = float(n.replace(',', ''))
                if val > 0:
                    return val
            except ValueError:
                pass
    return None


_SENTENCE_BOILERPLATE = [
    "cookie", "subscribe", "newsletter", "click here", "sign up",
    "privacy policy", "terms of service", "accept all", "manage consent",
    "you searched for", "found 0 posts", "found 1 post",
    "search results for", "showing results", "found ", " posts for",
    "log in", "register now",
]


def _extract_sentences_with_keyword(text: str, keyword: str, max_sentences: int = 3) -> list[str]:
    """Extract sentences containing a keyword, filtering out boilerplate."""
    sentences = re.split(r'[.!?\n]', text)
    results = []
    for s in sentences:
        s_stripped = s.strip()
        if keyword.lower() in s_stripped.lower() and len(s_stripped) > 20:
            # Skip boilerplate / search page UI text
            s_lower = s_stripped.lower()
            if any(bp in s_lower for bp in _SENTENCE_BOILERPLATE):
                continue
            # Skip section headers like "[gCaptain - Congestion]"
            if s_stripped.startswith('[') and ']' in s_stripped[:50]:
                continue
            results.append(s_stripped)
            if len(results) >= max_sentences:
                break
    return results


_BOILERPLATE_KEYWORDS = [
    "cookie", "subscribe", "newsletter", "click here", "sign up",
    "privacy policy", "terms of service", "accept all", "manage consent",
    "advertisement", "sponsored", "log in", "register now",
    "based on existing", "capacity available on board",
    "the percentage shown", "the light coloured bar",
    "you searched for", "found 0 posts", "found 1 post",
    "rank  operator", "operator  teu", "includes ",
    "search results for", "showing results",
    "found ", " posts for",
]


def _extract_headlines(text: str, keywords: list[str], max_headlines: int = 5) -> list[str]:
    """Extract headline-like lines (25-200 chars) matching any keyword.

    Filters out boilerplate (cookie banners, subscribe prompts, etc.).
    Returns deduplicated headlines in order of appearance.
    """
    if not text:
        return []
    lines = text.split('\n')
    headlines = []
    seen_lower = set()
    for line in lines:
        line = line.strip()
        if not (25 <= len(line) <= 200):
            continue
        # Skip blockquotes, table rows, and navigation-like lines
        if line.startswith('>') or line.startswith('|') or line.startswith('['):
            continue
        # Skip lines that look like table data (multiple double-spaces = columns)
        if line.count('  ') >= 3:
            continue
        # Skip comma-heavy lines (likely name lists, not headlines)
        if line.count(',') >= 4:
            continue
        lower = line.lower()
        # Must match at least one keyword
        if not any(kw.lower() in lower for kw in keywords):
            continue
        # Reject boilerplate
        if any(bp in lower for bp in _BOILERPLATE_KEYWORDS):
            continue
        # Deduplicate
        if lower in seen_lower:
            continue
        seen_lower.add(lower)
        headlines.append(line)
        if len(headlines) >= max_headlines:
            break
    return headlines


# ---------------------------------------------------------------------------
# Carrier capacity extraction (Alphaliner Top 100)
# ---------------------------------------------------------------------------

# Known top carriers in order
TOP_CARRIERS = [
    "MSC", "Maersk", "CMA CGM", "COSCO", "Hapag-Lloyd", "Hapag",
    "ONE", "Evergreen", "Yang Ming", "HMM", "Wan Hai", "PIL", "ZIM",
]

# Mapping of alternate names to canonical names
CARRIER_ALIASES = {
    "hapag-lloyd": "Hapag-Lloyd",
    "hapag lloyd": "Hapag-Lloyd",
    "cma cgm": "CMA CGM",
    "cma-cgm": "CMA CGM",
    "cosco": "COSCO",
    "cosco shipping": "COSCO",
    "yang ming": "Yang Ming",
    "wan hai": "Wan Hai",
    "wan hai lines": "Wan Hai",
    "ocean network express": "ONE",
    "pacific int'l lines": "PIL",
    "pacific international lines": "PIL",
    "mediterranean shipping": "MSC",
    "mediterranean shg co": "MSC",
}


def _normalize_carrier_name(name: str) -> Optional[str]:
    """Map a carrier name to its canonical form."""
    name_lower = name.lower().strip()
    # Direct match
    for carrier in TOP_CARRIERS:
        if carrier.lower() == name_lower:
            return carrier
    # Alias match
    for alias, canonical in CARRIER_ALIASES.items():
        if alias in name_lower:
            return canonical
    return None


def extract_carrier_capacity(sources: dict) -> dict:
    """Parse Alphaliner Top 100 data for carrier TEU values and growth percentages.

    Returns dict with:
        carriers: list of {name, teu, growth_pct} dicts
        total_growth: overall fleet growth %
        top_grower: name of carrier with highest growth
        biggest_reducer: name of carrier that shrank most
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "carriers": [],
        "total_growth": None,
        "top_grower": None,
        "top_grower_pct": None,
        "biggest_reducer": None,
        "biggest_reducer_pct": None,
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "carrier_news")
    if not text:
        return result

    # Extract carrier/fleet/capacity headlines as fallback content
    result["headlines"] = _extract_headlines(text, [
        "carrier", "fleet", "capacity", "TEU", "vessel", "ship",
        "container", "delivery", "newbuild", "orderbook", "MSC",
        "Maersk", "CMA CGM", "COSCO", "Hapag-Lloyd",
    ])

    carriers_found = {}

    # Strategy: Parse line-by-line to find carrier data rows.
    # Each carrier line typically has: carrier name, TEU value, and a growth %.
    # The key challenge is distinguishing "market share %" from "growth %".
    # We look for the keyword "growth" nearby, or pick the LAST percentage
    # on the line (growth is typically the rightmost column).
    lines = text.split('\n')
    for line in lines:
        line_lower = line.lower()
        matched_carrier = None
        for carrier in TOP_CARRIERS:
            if carrier.lower() in line_lower:
                # Avoid double-matching "Hapag" when "Hapag-Lloyd" is present
                if carrier == "Hapag" and "hapag-lloyd" in line_lower:
                    continue
                matched_carrier = carrier
                break

        if not matched_carrier:
            # Try alias matching
            for alias, canonical in CARRIER_ALIASES.items():
                if alias in line_lower:
                    if canonical not in carriers_found:
                        matched_carrier = canonical
                        break

        if not matched_carrier:
            continue

        if matched_carrier in carriers_found:
            continue

        # Extract TEU value (large number > 100,000)
        teu_value = None
        teu_pattern = re.findall(r'([\d,]+)\s*(?:TEU|teu)', line)
        if teu_pattern:
            try:
                teu_value = int(teu_pattern[0].replace(',', ''))
            except ValueError:
                pass

        if teu_value is None:
            # Try finding any large number that looks like TEU
            numbers = re.findall(r'[\d,]+', line)
            for n in numbers:
                try:
                    val = int(n.replace(',', ''))
                    if val > 100000:
                        teu_value = val
                        break
                except ValueError:
                    pass

        # Extract growth percentage — specifically look for "growth X.X%"
        growth_pct = None
        growth_match = re.search(r'growth\s+[-+]?([\d.]+)\s*%', line, re.IGNORECASE)
        if growth_match:
            try:
                growth_pct = float(growth_match.group(1))
                # Check if negative indicator present
                if re.search(r'growth\s+-', line, re.IGNORECASE) or \
                   re.search(r'(?:decline|decrease|reduc)', line, re.IGNORECASE):
                    growth_pct = -growth_pct
            except ValueError:
                pass

        if growth_pct is None:
            # Fallback: find all percentages on the line, take the last one
            # (in table format: share% then growth%)
            all_pcts = re.findall(r'([-+]?\d+\.?\d*)\s*%', line)
            if len(all_pcts) >= 2:
                # Last percentage is more likely to be growth
                try:
                    growth_pct = float(all_pcts[-1])
                except ValueError:
                    pass
            elif len(all_pcts) == 1:
                # Only one percentage — could be share or growth.
                # If "growth" is on the line, treat it as growth.
                try:
                    val = float(all_pcts[0])
                    if "growth" in line_lower or -25 <= val <= 25:
                        growth_pct = val
                except ValueError:
                    pass

        if teu_value and teu_value > 10000:
            carriers_found[matched_carrier] = {
                "name": matched_carrier,
                "teu": teu_value,
                "growth_pct": growth_pct,
            }
        elif growth_pct is not None:
            # No TEU but we have growth
            carriers_found[matched_carrier] = {
                "name": matched_carrier,
                "teu": None,
                "growth_pct": growth_pct,
            }

    # Pattern 2: Try broader "CarrierName ... TEU" pattern if line parsing missed some
    for carrier in TOP_CARRIERS:
        if carrier in carriers_found:
            continue
        if carrier == "Hapag" and "Hapag-Lloyd" in carriers_found:
            continue
        pattern = re.compile(
            re.escape(carrier) + r'[^.\n]{0,150}?([\d,]+)\s*(?:TEU|teu)',
            re.IGNORECASE,
        )
        match = pattern.search(text)
        if match:
            try:
                teu = int(match.group(1).replace(',', ''))
                if teu > 10000:
                    carriers_found[carrier] = {"name": carrier, "teu": teu, "growth_pct": None}
            except (ValueError, IndexError):
                pass

    # Remove "Hapag" if "Hapag-Lloyd" is already present (avoid duplication)
    if "Hapag-Lloyd" in carriers_found and "Hapag" in carriers_found:
        del carriers_found["Hapag"]

    if carriers_found:
        result["carriers"] = list(carriers_found.values())
        result["confidence"] = "high" if len(carriers_found) >= 6 else "medium" if len(carriers_found) >= 3 else "low"

        # Find top grower and biggest reducer
        carriers_with_growth = [c for c in carriers_found.values() if c["growth_pct"] is not None]
        if carriers_with_growth:
            top = max(carriers_with_growth, key=lambda c: c["growth_pct"])
            result["top_grower"] = top["name"]
            result["top_grower_pct"] = top["growth_pct"]

            bottom = min(carriers_with_growth, key=lambda c: c["growth_pct"])
            if bottom["growth_pct"] < 0:
                result["biggest_reducer"] = bottom["name"]
                result["biggest_reducer_pct"] = bottom["growth_pct"]

            # Estimate total growth as average
            all_pcts = [c["growth_pct"] for c in carriers_with_growth]
            result["total_growth"] = round(sum(all_pcts) / len(all_pcts), 1)

    return result


# ---------------------------------------------------------------------------
# Freight rates extraction (Freightos FBX / Drewry WCI)
# ---------------------------------------------------------------------------

def extract_freight_rates(sources: dict) -> dict:
    """Parse Freightos FBX and Drewry WCI pages for rate data.

    Returns dict with:
        fbx_global: current FBX global index value ($/FEU)
        fbx_change_pct: week-over-week or period change %
        wci_composite: Drewry WCI composite rate
        wci_change_pct: change %
        route_rates: dict of specific route rates if found
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "fbx_global": None,
        "fbx_change_pct": None,
        "wci_composite": None,
        "wci_change_pct": None,
        "route_rates": {},
        "confidence": "none",
    }

    # Parse Freightos FBX
    fbx_text = _get_source_data(sources, "freightos_index")
    if fbx_text:
        # Look for FBX global index value (dollar amount)
        dollar_vals = _find_dollar_values(fbx_text, near_keyword="FBX")
        if not dollar_vals:
            dollar_vals = _find_dollar_values(fbx_text, near_keyword="global")
        if not dollar_vals:
            dollar_vals = _find_dollar_values(fbx_text)

        if dollar_vals:
            # FBX global is typically $1000-$10000 range
            reasonable = [v for v in dollar_vals if 500 <= v <= 15000]
            if reasonable:
                result["fbx_global"] = reasonable[0]
                result["confidence"] = "medium"

        # Look for percentage changes
        pcts = _find_percentages(fbx_text, near_keyword="change")
        if not pcts:
            pcts = _find_percentages(fbx_text, near_keyword="week")
        if pcts:
            reasonable = [p for p in pcts if -50 <= p <= 100]
            if reasonable:
                result["fbx_change_pct"] = reasonable[0]

        # Look for specific route rates
        route_keywords = {
            "china_uswc": ["China", "US West Coast", "USWC", "FBX01"],
            "china_usec": ["China", "US East Coast", "USEC", "FBX03"],
            "china_europe": ["China", "Europe", "FBX11", "North Europe"],
        }
        for route_key, keywords in route_keywords.items():
            for kw in keywords:
                vals = _find_dollar_values(fbx_text, near_keyword=kw)
                reasonable = [v for v in vals if 500 <= v <= 15000]
                if reasonable:
                    result["route_rates"][route_key] = reasonable[0]
                    break

    # Parse Drewry WCI
    wci_text = _get_source_data(sources, "drewry_wci")
    if wci_text:
        dollar_vals = _find_dollar_values(wci_text, near_keyword="composite")
        if not dollar_vals:
            dollar_vals = _find_dollar_values(wci_text, near_keyword="WCI")
        if not dollar_vals:
            dollar_vals = _find_dollar_values(wci_text)

        if dollar_vals:
            reasonable = [v for v in dollar_vals if 500 <= v <= 15000]
            if reasonable:
                result["wci_composite"] = reasonable[0]
                if result["confidence"] == "none":
                    result["confidence"] = "medium"
                else:
                    result["confidence"] = "high"

        pcts = _find_percentages(wci_text, near_keyword="change")
        if not pcts:
            pcts = _find_percentages(wci_text, near_keyword="decrease")
        if not pcts:
            pcts = _find_percentages(wci_text, near_keyword="increase")
        if pcts:
            reasonable = [p for p in pcts if -50 <= p <= 100]
            if reasonable:
                result["wci_change_pct"] = reasonable[0]

    return result


# ---------------------------------------------------------------------------
# Schedule reliability extraction (Sea-Intelligence)
# ---------------------------------------------------------------------------

def extract_schedule_reliability(sources: dict) -> dict:
    """Parse Sea-Intelligence press room for reliability percentages.

    Returns dict with:
        global_reliability_pct: current global on-time %
        best_carrier: top performing carrier name
        best_carrier_pct: their reliability %
        worst_carrier: lowest performing carrier name
        worst_carrier_pct: their reliability %
        best_alliance: best performing alliance
        yoy_change: year-over-year change description
        historical: list of (year, pct) tuples if found
        confidence: 'high'|'medium'|'low'|'none'
    """
    _MONTHS = (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )
    _MONTH_NUM = {m.lower(): i + 1 for i, m in enumerate(_MONTHS)}
    _MONTH_PATTERN = "|".join(_MONTHS)

    result = {
        "global_reliability_pct": None,
        "best_carrier": None,
        "best_carrier_pct": None,
        "worst_carrier": None,
        "worst_carrier_pct": None,
        "best_alliance": None,
        "yoy_change": None,
        "historical": [],
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "schedule_reliability")
    if not text:
        return result

    # Extract headlines for fallback content
    result["headlines"] = _extract_headlines(text, [
        "reliability", "on-time", "schedule", "delay", "carrier",
        "performance", "alliance", "Sea-Intelligence",
    ])

    # Look for global reliability percentage
    reliability_pcts = _find_percentages(text, near_keyword="reliability")
    if not reliability_pcts:
        reliability_pcts = _find_percentages(text, near_keyword="on-time")
    if not reliability_pcts:
        reliability_pcts = _find_percentages(text, near_keyword="schedule")

    if reliability_pcts:
        # Global reliability is typically 30-85%
        reasonable = [p for p in reliability_pcts if 20 <= p <= 90]
        if reasonable:
            result["global_reliability_pct"] = reasonable[0]
            result["confidence"] = "medium"

    # ---- Monthly data from article titles ----
    # Sea-Intelligence titles have "62.8% in December 2025" (percent BEFORE year)
    # Reverse regex: PERCENT ... MONTH YEAR
    monthly_data = []  # list of (year, month_num, pct) for chart
    reverse_pattern = re.compile(
        r'([\d.]+)\s*%\s*(?:in|for|during)\s+(' + _MONTH_PATTERN + r')\s+(20[12]\d)',
        re.IGNORECASE,
    )
    for match in reverse_pattern.finditer(text):
        try:
            pct = float(match.group(1))
            month_name = match.group(2).lower()
            year = int(match.group(3))
            month_num = _MONTH_NUM.get(month_name, 0)
            if 20 <= pct <= 95 and 2020 <= year <= 2026 and month_num:
                monthly_data.append((year, month_num, pct))
                # Use the most recent as global reliability if not yet set
                if result["global_reliability_pct"] is None:
                    result["global_reliability_pct"] = pct
                    result["confidence"] = "medium"
        except ValueError:
            pass

    # Also try forward pattern: MONTH YEAR ... PERCENT
    forward_month_pattern = re.compile(
        r'(' + _MONTH_PATTERN + r')\s+(20[12]\d)\D{0,40}?([\d.]+)\s*%',
        re.IGNORECASE,
    )
    for match in forward_month_pattern.finditer(text):
        try:
            month_name = match.group(1).lower()
            year = int(match.group(2))
            pct = float(match.group(3))
            month_num = _MONTH_NUM.get(month_name, 0)
            if 20 <= pct <= 95 and 2020 <= year <= 2026 and month_num:
                monthly_data.append((year, month_num, pct))
        except ValueError:
            pass

    # Deduplicate monthly data by (year, month) keeping first occurrence
    seen_monthly = {}
    for year, month_num, pct in monthly_data:
        key = (year, month_num)
        if key not in seen_monthly:
            seen_monthly[key] = pct

    # Sort by (year, month) and use as historical data with month labels
    if seen_monthly:
        sorted_monthly = sorted(seen_monthly.items())
        # Convert to (label, pct) tuples for chart display
        month_abbrevs = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        # Override historical with monthly granularity if we got good data
        result["historical"] = [
            (f"{month_abbrevs[m]} {y}", pct)
            for (y, m), pct in sorted_monthly
        ]
        # Pick the most recent as global_reliability_pct
        latest_key = sorted_monthly[-1][0]
        result["global_reliability_pct"] = seen_monthly[latest_key]
        result["confidence"] = "medium"

    # Look for carrier-specific reliability
    for carrier in TOP_CARRIERS:
        pcts = _find_percentages(text, near_keyword=carrier, window=150)
        reasonable = [p for p in pcts if 20 <= p <= 95]
        if reasonable:
            pct = reasonable[0]
            if result["best_carrier_pct"] is None or pct > result["best_carrier_pct"]:
                result["best_carrier"] = carrier
                result["best_carrier_pct"] = pct
            if result["worst_carrier_pct"] is None or pct < result["worst_carrier_pct"]:
                result["worst_carrier"] = carrier
                result["worst_carrier_pct"] = pct

    # Look for alliance mentions
    alliances = {
        "Gemini Cooperation": ["Gemini", "Maersk.*Hapag", "Hapag.*Maersk"],
        "Ocean Alliance": ["Ocean Alliance", "COSCO.*CMA", "CMA.*COSCO"],
        "Premier Alliance": ["Premier Alliance", "ONE.*HMM.*Yang Ming"],
    }
    for alliance_name, patterns in alliances.items():
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                nearby_pcts = _find_percentages(text, near_keyword=alliance_name.split()[0], window=200)
                reasonable = [p for p in nearby_pcts if 20 <= p <= 95]
                if reasonable and (result.get("_best_alliance_pct") is None or reasonable[0] > result.get("_best_alliance_pct", 0)):
                    result["best_alliance"] = alliance_name
                    result["_best_alliance_pct"] = reasonable[0]
                break

    # Clean up internal tracking field
    result.pop("_best_alliance_pct", None)

    # Look for year-over-year trend
    yoy_sentences = _extract_sentences_with_keyword(text, "year-over-year") or \
                    _extract_sentences_with_keyword(text, "YoY") or \
                    _extract_sentences_with_keyword(text, "compared to")
    if yoy_sentences:
        result["yoy_change"] = yoy_sentences[0]

    # If monthly parsing didn't populate historical, fall back to year-level
    if not result["historical"]:
        # Forward: YEAR ... PERCENT
        year_pct_pattern = re.compile(r'(20[12]\d)\D{0,30}?([\d.]+)\s*%')
        for match in year_pct_pattern.finditer(text):
            try:
                year = int(match.group(1))
                pct = float(match.group(2))
                if 2016 <= year <= 2026 and 10 <= pct <= 95:
                    result["historical"].append((str(year), pct))
            except ValueError:
                pass

        # Reverse: PERCENT ... YEAR
        pct_year_pattern = re.compile(r'([\d.]+)\s*%\D{0,30}?(20[12]\d)')
        for match in pct_year_pattern.finditer(text):
            try:
                pct = float(match.group(1))
                year = int(match.group(2))
                if 2016 <= year <= 2026 and 10 <= pct <= 95:
                    result["historical"].append((str(year), pct))
            except ValueError:
                pass

        # Deduplicate and sort
        if result["historical"]:
            seen = {}
            for label, pct in result["historical"]:
                if label not in seen:
                    seen[label] = pct
            result["historical"] = sorted(seen.items())

    if len(result["historical"]) >= 3:
        result["confidence"] = "high"

    return result


# ---------------------------------------------------------------------------
# Red Sea / Suez Canal status extraction
# ---------------------------------------------------------------------------

def extract_red_sea_status(sources: dict) -> dict:
    """Parse news articles for carrier routing decisions regarding Red Sea/Suez.

    Returns dict with:
        maersk_status: description of Maersk's current routing
        cma_cgm_status: description of CMA CGM's current routing
        others_status: general status of other carriers
        suez_transit_pct: approximate % of traffic through Suez if found
        headlines: list of recent relevant headlines
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "maersk_status": None,
        "cma_cgm_status": None,
        "others_status": None,
        "suez_transit_pct": None,
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "red_sea")
    if not text:
        return result

    result["confidence"] = "low"

    # Extract Maersk status
    maersk_sentences = _extract_sentences_with_keyword(text, "Maersk")
    if maersk_sentences:
        # Look for routing keywords
        for sentence in maersk_sentences:
            lower = sentence.lower()
            if any(kw in lower for kw in ["suez", "red sea", "cape", "routing", "return", "resume", "divert"]):
                result["maersk_status"] = sentence[:200]
                result["confidence"] = "medium"
                break
        if result["maersk_status"] is None:
            result["maersk_status"] = maersk_sentences[0][:200]

    # Extract CMA CGM status
    cma_sentences = _extract_sentences_with_keyword(text, "CMA CGM")
    if not cma_sentences:
        cma_sentences = _extract_sentences_with_keyword(text, "CMA")
    if cma_sentences:
        for sentence in cma_sentences:
            lower = sentence.lower()
            if any(kw in lower for kw in ["suez", "red sea", "cape", "routing", "return", "resume", "divert"]):
                result["cma_cgm_status"] = sentence[:200]
                result["confidence"] = "medium"
                break
        if result["cma_cgm_status"] is None:
            result["cma_cgm_status"] = cma_sentences[0][:200]

    # General status keywords for other carriers
    general_sentences = []
    for keyword in ["carriers", "shipping lines", "Cape of Good Hope", "Suez Canal"]:
        general_sentences.extend(_extract_sentences_with_keyword(text, keyword, max_sentences=2))
    if general_sentences:
        result["others_status"] = general_sentences[0][:200]

    # Look for Suez transit percentage
    suez_pcts = _find_percentages(text, near_keyword="Suez")
    if not suez_pcts:
        suez_pcts = _find_percentages(text, near_keyword="transit")
    if suez_pcts:
        reasonable = [p for p in suez_pcts if 5 <= p <= 100]
        if reasonable:
            result["suez_transit_pct"] = reasonable[0]

    # Extract headlines (lines that look like article titles)
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if 30 < len(line) < 150:
            lower = line.lower()
            if any(kw in lower for kw in ["red sea", "suez", "houthi", "cape", "shipping", "carrier"]):
                if not any(kw in lower for kw in ["cookie", "subscribe", "newsletter", "click"]):
                    result["headlines"].append(line)
                    if len(result["headlines"]) >= 5:
                        break

    if result["maersk_status"] and result["cma_cgm_status"]:
        result["confidence"] = "high"

    return result


# ---------------------------------------------------------------------------
# Port congestion extraction
# ---------------------------------------------------------------------------

def extract_port_congestion(sources: dict) -> dict:
    """Parse news for congestion levels, equipment availability, dwell times.

    Returns dict with:
        congestion_level: description of current congestion
        equipment_status: description of container/equipment availability
        key_ports: list of ports mentioned with congestion issues
        dwell_time_days: average dwell time if found
        headlines: list of recent relevant headlines
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "congestion_level": None,
        "equipment_status": None,
        "key_ports": [],
        "dwell_time_days": None,
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "port_congestion")
    if not text:
        return result

    result["confidence"] = "low"

    # Extract congestion-related sentences
    congestion_sentences = _extract_sentences_with_keyword(text, "congestion")
    if congestion_sentences:
        result["congestion_level"] = congestion_sentences[0][:200]
        result["confidence"] = "medium"

    # Extract equipment-related sentences
    equip_sentences = _extract_sentences_with_keyword(text, "equipment") or \
                      _extract_sentences_with_keyword(text, "container shortage") or \
                      _extract_sentences_with_keyword(text, "empty container")
    if equip_sentences:
        result["equipment_status"] = equip_sentences[0][:200]

    # Find mentioned ports
    port_names = [
        "Shanghai", "Singapore", "Ningbo", "Shenzhen", "Busan", "Hong Kong",
        "Los Angeles", "Long Beach", "New York", "Savannah", "Rotterdam",
        "Hamburg", "Antwerp", "Felixstowe", "Colombo", "Port Klang",
        "Tanjung Pelepas", "Laem Chabang", "Ho Chi Minh", "Jakarta",
    ]
    for port in port_names:
        if port.lower() in text.lower():
            result["key_ports"].append(port)

    # Look for dwell time numbers
    dwell_val = _find_number_near_keyword(text, "dwell time")
    if dwell_val is None:
        dwell_val = _find_number_near_keyword(text, "dwell")
    if dwell_val and 1 <= dwell_val <= 30:
        result["dwell_time_days"] = dwell_val

    # Extract headlines
    lines = text.split('\n')
    for line in lines:
        line = line.strip()
        if 30 < len(line) < 150:
            lower = line.lower()
            if any(kw in lower for kw in ["congestion", "port", "equipment", "terminal", "container"]):
                if not any(kw in lower for kw in ["cookie", "subscribe", "newsletter"]):
                    result["headlines"].append(line)
                    if len(result["headlines"]) >= 5:
                        break

    return result


# ---------------------------------------------------------------------------
# Trade flow / tariff extraction
# ---------------------------------------------------------------------------

def extract_trade_flow_trends(sources: dict) -> dict:
    """Parse FreightWaves/Loadstar for volume trends, tariff impacts.

    Returns dict with:
        na_import_trend: description of North America import trend
        global_trade_trend: description of global trade trend
        tariff_impact: description of tariff impact
        volume_change_pct: percentage change in volumes if found
        key_trends: list of key trend sentences
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "na_import_trend": None,
        "global_trade_trend": None,
        "tariff_impact": None,
        "volume_change_pct": None,
        "key_trends": [],
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "trade_flows")
    if not text:
        return result

    result["confidence"] = "low"

    # Extract headlines with broadened keywords
    result["headlines"] = _extract_headlines(text, [
        "import", "export", "tariff", "freight", "demand", "cargo",
        "ocean", "rate", "volume", "trade", "container", "shipping",
        "pull-forward", "front-loading", "supply chain",
    ])

    # NA import trend — broadened keyword search
    na_sentences = _extract_sentences_with_keyword(text, "US import") or \
                   _extract_sentences_with_keyword(text, "North America") or \
                   _extract_sentences_with_keyword(text, "NA import") or \
                   _extract_sentences_with_keyword(text, "import volume") or \
                   _extract_sentences_with_keyword(text, "import demand")
    if na_sentences:
        result["na_import_trend"] = na_sentences[0][:200]
        result["confidence"] = "medium"
    elif result["headlines"]:
        # Use first headline mentioning import as fallback
        for hl in result["headlines"]:
            if any(kw in hl.lower() for kw in ["import", "us", "america", "demand"]):
                result["na_import_trend"] = hl[:200]
                result["confidence"] = "medium"
                break

    # Global trade trend — broadened keyword search
    global_sentences = _extract_sentences_with_keyword(text, "global trade") or \
                       _extract_sentences_with_keyword(text, "world trade") or \
                       _extract_sentences_with_keyword(text, "container trade") or \
                       _extract_sentences_with_keyword(text, "ocean freight") or \
                       _extract_sentences_with_keyword(text, "freight rate") or \
                       _extract_sentences_with_keyword(text, "shipping")
    if global_sentences:
        result["global_trade_trend"] = global_sentences[0][:200]
    elif result["headlines"]:
        # Use first headline mentioning trade/freight as fallback
        for hl in result["headlines"]:
            if any(kw in hl.lower() for kw in ["trade", "freight", "ocean", "rate", "shipping"]):
                result["global_trade_trend"] = hl[:200]
                break

    # Tariff impact
    tariff_sentences = _extract_sentences_with_keyword(text, "tariff")
    if tariff_sentences:
        result["tariff_impact"] = tariff_sentences[0][:200]
        result["confidence"] = "medium"

    # Volume change percentage
    vol_pcts = _find_percentages(text, near_keyword="volume")
    if not vol_pcts:
        vol_pcts = _find_percentages(text, near_keyword="import")
    if vol_pcts:
        reasonable = [p for p in vol_pcts if -50 <= p <= 50]
        if reasonable:
            result["volume_change_pct"] = reasonable[0]

    # Key trends — broadened keyword set
    for kw in ["demand", "volume", "trade", "cargo", "import", "tariff", "freight", "ocean", "rate"]:
        trends = _extract_sentences_with_keyword(text, kw, max_sentences=1)
        result["key_trends"].extend(trends)
        if len(result["key_trends"]) >= 3:
            break

    return result


# ---------------------------------------------------------------------------
# Overcapacity / delivery projections extraction
# ---------------------------------------------------------------------------

def extract_overcapacity_data(sources: dict) -> dict:
    """Parse carrier news for orderbook and delivery projections.

    Returns dict with:
        growth_2026: projected fleet growth % for 2026
        growth_2027: projected fleet growth % for 2027
        growth_2028: projected fleet growth % for 2028
        orderbook_teu: total orderbook in TEU if found
        orderbook_pct_of_fleet: orderbook as % of existing fleet
        delivery_projections: list of (year, value) if found
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "growth_2026": None,
        "growth_2027": None,
        "growth_2028": None,
        "orderbook_teu": None,
        "orderbook_pct_of_fleet": None,
        "delivery_projections": [],
        "headlines": [],
        "confidence": "none",
    }

    text = _get_source_data(sources, "carrier_news")
    if not text:
        return result

    # Extract orderbook/delivery/overcapacity headlines as fallback
    result["headlines"] = _extract_headlines(text, [
        "orderbook", "order book", "delivery", "overcapacity",
        "newbuild", "fleet growth", "vessel", "capacity",
        "TEU", "tonnage", "accelerat",
    ])

    # Look for year-specific growth projections using line-level patterns.
    # We need to find growth/fleet/capacity projections, NOT carrier-row data.
    # Patterns like: "+6.2% in 2026", "2026 ... +X%", "projected at X% in 2026"
    _growth_context_keywords = ["growth", "fleet", "capacity", "projected", "deliver", "orderbook", "forecast", "accelerat"]

    # Split by lines (not periods, to avoid breaking on decimal points like "6.2%")
    text_lines = text.split('\n')

    for year, key in [("2026", "growth_2026"), ("2027", "growth_2027"), ("2028", "growth_2028")]:
        # Strategy 1: Look for "X% in YEAR" pattern anywhere in the text
        pattern1 = re.compile(r'[+~]?\s*([\d.]+)\s*%\s*(?:in|for|by)\s*' + year, re.IGNORECASE)
        match1 = pattern1.search(text)
        if match1:
            try:
                p = float(match1.group(1))
                if 1 <= p <= 20:
                    result[key] = p
                    result["confidence"] = "low" if result["confidence"] == "none" else result["confidence"]
                    continue
            except ValueError:
                pass

        # Strategy 2: Look for "YEAR ... X%" on lines with growth-context keywords
        for line in text_lines:
            if year not in line:
                continue
            line_lower = line.lower()
            if not any(kw in line_lower for kw in _growth_context_keywords):
                continue
            # This line has the year AND a growth context — extract percentages
            pcts = re.findall(r'[+~]?\s*([\d.]+)\s*%', line)
            for p_str in pcts:
                try:
                    p = float(p_str)
                    if 1 <= p <= 20:
                        result[key] = p
                        result["confidence"] = "low" if result["confidence"] == "none" else result["confidence"]
                        break
                except ValueError:
                    pass
            if result[key] is not None:
                break

    # Look for orderbook data
    orderbook_val = _find_number_near_keyword(text, "orderbook")
    if orderbook_val is None:
        orderbook_val = _find_number_near_keyword(text, "order book")
    if orderbook_val and orderbook_val > 100000:
        result["orderbook_teu"] = int(orderbook_val)

    # Orderbook % — look specifically in sentences with "orderbook"/"order book"
    for sentence in text.replace('\n', '. ').split('.'):
        sent_lower = sentence.lower()
        if "orderbook" in sent_lower or "order book" in sent_lower:
            pcts = re.findall(r'([\d.]+)\s*%', sentence)
            for p_str in pcts:
                try:
                    p = float(p_str)
                    if 10 <= p <= 60:
                        result["orderbook_pct_of_fleet"] = p
                        break
                except ValueError:
                    pass
            if result["orderbook_pct_of_fleet"] is not None:
                break

    # Try to find delivery numbers per year
    for year in range(2024, 2031):
        year_str = str(year)
        # Look for patterns like "2026: X.X Mteu" or "2026 deliveries: X million TEU"
        pattern = re.compile(
            year_str + r'[^.]{0,80}?([\d.]+)\s*(?:M\s*teu|million\s*TEU|Mteu)',
            re.IGNORECASE,
        )
        match = pattern.search(text)
        if match:
            try:
                val = float(match.group(1))
                if 0.1 <= val <= 10:  # Reasonable Mteu delivery value
                    result["delivery_projections"].append((year, val))
            except ValueError:
                pass

    if any([result["growth_2026"], result["growth_2027"], result["growth_2028"]]):
        result["confidence"] = "medium"
    if result["delivery_projections"] and len(result["delivery_projections"]) >= 2:
        result["confidence"] = "high"

    # Also check trade flows source for overcapacity mentions
    trade_text = _get_source_data(sources, "trade_flows")
    if trade_text:
        trade_lines = trade_text.split('\n')
        for year, key in [("2026", "growth_2026"), ("2027", "growth_2027"), ("2028", "growth_2028")]:
            if result[key] is not None:
                continue
            # Try "X% in YEAR" pattern first
            pattern1 = re.compile(r'[+~]?\s*([\d.]+)\s*%\s*(?:in|for|by)\s*' + year, re.IGNORECASE)
            match1 = pattern1.search(trade_text)
            if match1:
                try:
                    p = float(match1.group(1))
                    if 1 <= p <= 20:
                        result[key] = p
                        continue
                except ValueError:
                    pass
            # Line-based fallback
            for line in trade_lines:
                if year not in line:
                    continue
                line_lower = line.lower()
                if not any(kw in line_lower for kw in _growth_context_keywords):
                    continue
                pcts = re.findall(r'[+~]?\s*([\d.]+)\s*%', line)
                for p_str in pcts:
                    try:
                        p = float(p_str)
                        if 1 <= p <= 20:
                            result[key] = p
                            break
                    except ValueError:
                        pass
                if result[key] is not None:
                    break

    return result


# ---------------------------------------------------------------------------
# Client-specific intelligence extraction
# ---------------------------------------------------------------------------

def extract_client_intel(sources: dict, client_name: str) -> dict:
    """Parse ImportGenius for import volumes, top origins, top ports.
    Parse Wikipedia for industry/HQ info.
    Parse news for recent headlines.

    Returns dict with:
        shipment_count: number of shipments if found
        top_origins: list of origin countries
        top_ports: list of US ports used
        industry: industry/sector description
        headquarters: HQ location
        recent_headlines: list of news headlines
        confidence: 'high'|'medium'|'low'|'none'
    """
    result = {
        "shipment_count": None,
        "top_origins": [],
        "top_ports": [],
        "top_foreign_ports": [],
        "top_trading_partner": None,
        "industry": None,
        "headquarters": None,
        "annual_revenue": None,
        "store_count": None,
        "employee_count": None,
        "earnings_headlines": [],
        "recent_headlines": [],
        "confidence": "none",
    }

    # Parse ImportGenius data
    ig_text = _get_source_data(sources, "importgenius")
    if ig_text:
        result["confidence"] = "low"

        # Look for shipment count
        shipment_val = _find_number_near_keyword(ig_text, "shipment")
        if shipment_val is None:
            shipment_val = _find_number_near_keyword(ig_text, "record")
        if shipment_val and shipment_val >= 1:
            result["shipment_count"] = int(shipment_val)

        # Look for origin countries
        countries = [
            "China", "Vietnam", "India", "Bangladesh", "Indonesia", "Thailand",
            "Malaysia", "Taiwan", "South Korea", "Japan", "Cambodia", "Philippines",
            "Pakistan", "Sri Lanka", "Turkey", "Italy", "Germany", "Mexico",
            "Brazil", "Colombia", "Peru", "Chile", "Hong Kong",
        ]
        for country in countries:
            if country.lower() in ig_text.lower():
                result["top_origins"].append(country)

        # Determine top trading partner (most frequently mentioned origin)
        if result["top_origins"]:
            # Simple heuristic: first origin found is often the primary one
            result["top_trading_partner"] = result["top_origins"][0]

        # Look for US ports
        us_ports = [
            "Los Angeles", "Long Beach", "New York", "Newark", "Savannah",
            "Houston", "Charleston", "Norfolk", "Seattle", "Tacoma",
            "Oakland", "Miami", "Baltimore", "Philadelphia", "Boston",
        ]
        for port in us_ports:
            if port.lower() in ig_text.lower():
                result["top_ports"].append(port)

        # Look for foreign ports (non-US)
        foreign_ports = [
            "Kaohsiung", "Hong Kong", "Shanghai", "Ningbo", "Busan",
            "Shenzhen", "Yantian", "Singapore", "Ho Chi Minh", "Haiphong",
            "Colombo", "Port Klang", "Tanjung Pelepas", "Laem Chabang",
            "Xiamen", "Qingdao", "Tianjin", "Guangzhou", "Jakarta",
            "Manila", "Chittagong", "Mumbai", "Chennai",
        ]
        for port in foreign_ports:
            if port.lower() in ig_text.lower():
                result["top_foreign_ports"].append(port)

        if result["top_origins"] or result["top_ports"]:
            result["confidence"] = "medium"

    # Parse Wikipedia for company info
    wiki_text = _get_source_data(sources, "wikipedia")
    if wiki_text:
        # Industry extraction
        industry_sentences = _extract_sentences_with_keyword(wiki_text, "industry") or \
                             _extract_sentences_with_keyword(wiki_text, "company") or \
                             _extract_sentences_with_keyword(wiki_text, "manufacturer") or \
                             _extract_sentences_with_keyword(wiki_text, "retailer")
        if industry_sentences:
            result["industry"] = industry_sentences[0][:200]

        # HQ extraction
        hq_sentences = _extract_sentences_with_keyword(wiki_text, "headquarter") or \
                       _extract_sentences_with_keyword(wiki_text, "based in") or \
                       _extract_sentences_with_keyword(wiki_text, "head office")
        if hq_sentences:
            result["headquarters"] = hq_sentences[0][:200]

        # Revenue extraction — look for "$X.X billion" or "$X billion" or "US$X.X billion"
        revenue_match = re.search(
            r'(?:US)?\$\s*([\d,.]+)\s*(?:billion|B)\b', wiki_text, re.IGNORECASE
        )
        if revenue_match:
            try:
                val = float(revenue_match.group(1).replace(',', ''))
                if 0.01 <= val <= 1000:  # Reasonable revenue range in billions
                    result["annual_revenue"] = f"${val}B"
            except ValueError:
                pass
        if result["annual_revenue"] is None:
            # Try millions
            revenue_match_m = re.search(
                r'(?:US)?\$\s*([\d,.]+)\s*(?:million|M)\b', wiki_text, re.IGNORECASE
            )
            if revenue_match_m:
                try:
                    val = float(revenue_match_m.group(1).replace(',', ''))
                    if 1 <= val <= 999999:
                        result["annual_revenue"] = f"${val}M"
                except ValueError:
                    pass

        # Store/location count — handle both "767 stores" and "stores 767"
        store_match = re.search(
            r'([\d,]+)\s*(?:stores?|locations?|outlets?|shops?|branches)\b', wiki_text, re.IGNORECASE
        )
        if not store_match:
            store_match = re.search(
                r'(?:stores?|locations?|outlets?|shops?|branches)\s+([\d,]+)', wiki_text, re.IGNORECASE
            )
        if store_match:
            try:
                val = int(store_match.group(1).replace(',', ''))
                if 1 <= val <= 100000:
                    result["store_count"] = val
            except ValueError:
                pass

        # Employee count — handle both "39,000 employees" and "employees 39,000"
        emp_match = re.search(
            r'([\d,]+)\s*(?:employees?|workers?|staff|associates)\b', wiki_text, re.IGNORECASE
        )
        if not emp_match:
            emp_match = re.search(
                r'(?:employees?|workers?|staff|associates)\s+([\d,]+)', wiki_text, re.IGNORECASE
            )
        if emp_match:
            try:
                val = int(emp_match.group(1).replace(',', ''))
                if 100 <= val <= 10000000:
                    result["employee_count"] = val
            except ValueError:
                pass

    # Parse earnings news for financial headlines
    earnings_text = _get_source_data(sources, "earnings_news")
    if earnings_text:
        result["earnings_headlines"] = _extract_headlines(earnings_text, [
            "revenue", "earnings", "profit", "loss", "tariff", "cost",
            "guidance", "outlook", "CEO", "CFO", "quarter", "fiscal",
            "impact", "margin", client_name.split()[0] if client_name else "",
        ])

    # Parse Google News
    news_text = _get_source_data(sources, "google_news")
    if news_text:
        lines = news_text.strip().split('\n')
        for line in lines:
            line = line.strip()
            if len(line) > 20:
                result["recent_headlines"].append(line[:200])
                if len(result["recent_headlines"]) >= 5:
                    break

    if result["industry"] or (result["top_origins"] and result["top_ports"]):
        result["confidence"] = "high" if len(result["top_origins"]) >= 2 else "medium"

    return result


# ---------------------------------------------------------------------------
# Main extraction orchestrator
# ---------------------------------------------------------------------------

def extract_all(collected_data: dict, client_name: str = "") -> dict:
    """Run all extractors on collected data and return structured results.

    Args:
        collected_data: The output from data_collector.collect_all()
        client_name: Client company name for client-specific extraction

    Returns:
        Dict with all extraction results keyed by category.
    """
    sources = collected_data.get("sources", {})

    extracted = {
        "freight_rates": extract_freight_rates(sources),
        "carrier_capacity": extract_carrier_capacity(sources),
        "schedule_reliability": extract_schedule_reliability(sources),
        "red_sea_status": extract_red_sea_status(sources),
        "port_congestion": extract_port_congestion(sources),
        "trade_flow_trends": extract_trade_flow_trends(sources),
        "overcapacity": extract_overcapacity_data(sources),
    }

    if client_name:
        extracted["client_intel"] = extract_client_intel(sources, client_name)
    else:
        extracted["client_intel"] = {
            "shipment_count": None,
            "top_origins": [],
            "top_ports": [],
            "top_foreign_ports": [],
            "top_trading_partner": None,
            "industry": None,
            "headquarters": None,
            "annual_revenue": None,
            "store_count": None,
            "employee_count": None,
            "earnings_headlines": [],
            "recent_headlines": [],
            "confidence": "none",
        }

    # Summary of extraction quality
    confidences = {k: v.get("confidence", "none") for k, v in extracted.items()}
    high_count = sum(1 for c in confidences.values() if c == "high")
    medium_count = sum(1 for c in confidences.values() if c == "medium")

    extracted["_summary"] = {
        "total_categories": len(confidences),
        "high_confidence": high_count,
        "medium_confidence": medium_count,
        "overall": "good" if high_count >= 3 else "partial" if medium_count >= 2 else "limited",
    }

    print(f"[data_extractor] Extraction complete: {confidences}")
    print(f"[data_extractor] Overall quality: {extracted['_summary']['overall']}")

    return extracted
