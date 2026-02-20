"""
AI content generation service for QBR Market Updates slides.

Uses Claude API to analyze collected market data and generate
structured slide content. Falls back to template-based content
if no API key is configured.
"""

import json
from datetime import datetime
from typing import Optional

from app.config import ANTHROPIC_API_KEY


def _get_claude_client():
    """Get Anthropic client, or None if not configured."""
    if not ANTHROPIC_API_KEY:
        return None
    try:
        import anthropic
        return anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    except Exception:
        return None


SYSTEM_PROMPT = """You are a senior freight forwarding market analyst preparing a Quarterly Business Review (QBR) presentation for a specific client. You produce concise, data-driven slide content for an executive audience.

You tailor every slide to the specific client based on their industry, trade patterns, import volumes, and business context. Generic content is unacceptable — every bullet should connect market dynamics to what matters for THIS client.

Your output must be valid JSON matching the requested schema exactly. Do not include markdown fences or extra text outside the JSON."""


def _build_content_prompt(collected_data: dict, client_name: str, quarter: str, trade_lanes: str) -> str:
    """Build the prompt with all collected data for Claude to analyze."""

    sources = collected_data.get("sources", {})

    # Separate market data from client-specific data
    market_texts = []
    client_texts = []
    for key, src in sources.items():
        if src.get("status") != "ok" or not src.get("data"):
            continue
        category = src.get("category", "market")
        entry = f"=== {src['source']} ===\n{src['data'][:3000]}"
        if category.startswith("client"):
            client_texts.append(entry)
        else:
            market_texts.append(entry)

    market_data = "\n\n".join(market_texts) if market_texts else "(No market data collected)"
    client_data = "\n\n".join(client_texts) if client_texts else "(No client-specific data collected)"

    return f"""Generate content for 7 QBR "Market Updates" slides for {client_name or 'our client'} ({quarter}).

Trade lanes of interest: {trade_lanes or 'Asia to US/Europe'}

=== CLIENT-SPECIFIC INTELLIGENCE ===
{client_data}

=== MARKET INTELLIGENCE DATA ===
{market_data}

IMPORTANT INSTRUCTIONS:
- Use the client intelligence to tailor EVERY slide to {client_name or 'this client'}'s specific situation
- Reference the client's industry, key trade lanes, import patterns, and business context in your analysis
- In action items, provide recommendations specific to {client_name or 'the client'}'s trade patterns and business
- Use specific numbers, carrier names, percentages, and dates from the collected data
- If a client imports from specific origins (e.g., China, Vietnam, Malaysia), emphasize market dynamics for those regions
- Connect macro trends to how they impact {client_name or 'the client'}'s supply chain specifically

Generate a JSON object with exactly these 7 keys. Each slide should have a "title" (string), "subtitle" (string), and "bullets" (array of strings, 3-5 per slide). Some slides also need "data_points" (key-value pairs for charts/callouts).

{{
  "trade_flows": {{
    "title": "Trade Flows Are Reshaping",
    "subtitle": "How tariffs, demand shifts, and routing changes affect {client_name or 'your'} volumes",
    "bullets": ["...", "...", "..."],
    "data_points": {{"na_import_trend": "...", "global_trade_trend": "...", "tariff_impact": "..."}}
  }},
  "red_sea": {{
    "title": "Red Sea / Suez Canal Situation Update",
    "subtitle": "Current status and impact on {client_name or 'your'} routing",
    "bullets": ["...", "...", "..."],
    "data_points": {{"maersk_status": "...", "cma_cgm_status": "...", "others_status": "..."}}
  }},
  "port_operations": {{
    "title": "Port Operations & Equipment Availability",
    "subtitle": "Congestion and equipment at {client_name or 'your'} key ports",
    "bullets": ["...", "...", "..."],
    "data_points": {{"asia_congestion": "...", "equipment_status": "...", "timeliness_trend": "..."}}
  }},
  "fleet_capacity": {{
    "title": "Top Carrier Fleet Capacity Growth",
    "subtitle": "Fleet expansion and implications for {client_name or 'your'} carrier strategy",
    "bullets": ["...", "...", "..."],
    "data_points": {{"total_growth": "...", "top_grower": "...", "capacity_reduction": "..."}}
  }},
  "overcapacity": {{
    "title": "Overcapacity Outlook",
    "subtitle": "Rate implications for {client_name or 'your'} contract strategy",
    "bullets": ["...", "...", "..."],
    "data_points": {{"2026_growth": "...", "2027_growth": "...", "2028_growth": "..."}}
  }},
  "schedule_reliability": {{
    "title": "Schedule Reliability",
    "subtitle": "On-time performance on {client_name or 'your'} key trade lanes",
    "bullets": ["...", "...", "..."],
    "data_points": {{"global_reliability": "...", "best_alliance": "...", "worst_lane": "..."}}
  }},
  "action_items": {{
    "title": "Strategic Ocean Action Items",
    "subtitle": "Recommended priorities for {client_name or 'your organization'}",
    "bullets": ["...", "...", "...", "..."]
  }}
}}

Keep each bullet to 1-2 sentences max. Be specific and actionable."""


def generate_content_with_claude(
    collected_data: dict,
    client_name: str,
    quarter: str,
    trade_lanes: str,
) -> Optional[dict]:
    """Use Claude to generate slide content from collected data."""
    client = _get_claude_client()
    if client is None:
        return None

    prompt = _build_content_prompt(collected_data, client_name, quarter, trade_lanes)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text.strip()

        # Strip markdown fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[1]
            if text.endswith("```"):
                text = text[:-3]

        return json.loads(text)
    except Exception as e:
        print(f"[ai_content] Claude API error: {e}")
        return None


def generate_fallback_content(
    client_name: str,
    quarter: str,
    trade_lanes: str,
) -> dict:
    """Generate template-based content when Claude API is unavailable."""
    now = datetime.now()
    year = now.year

    return {
        "trade_flows": {
            "title": "Trade Flows Are Reshaping",
            "subtitle": f"Global trade dynamics impacting {trade_lanes or 'Asia-US/EU routes'}",
            "bullets": [
                f"Global container trade volumes show mixed signals heading into {year}, with Asia-origin shipments remaining resilient despite geopolitical headwinds.",
                "US-bound container imports contracted due to ongoing tariff escalation, while rest-of-world destinations saw volume growth as Chinese exporters redirected cargo.",
                f"The tariff effect continues to widen the gap between NA imports and global trade trends, creating both risks and opportunities for {client_name or 'shippers'}.",
            ],
            "data_points": {
                "na_import_trend": "Declining YoY",
                "global_trade_trend": "Moderate growth",
                "tariff_impact": "Widening gap since Q2 2025",
            },
        },
        "red_sea": {
            "title": "Red Sea / Suez Canal Situation Update",
            "subtitle": "Carrier response to Houthi disruption and potential normalization",
            "bullets": [
                "Maersk has announced a structural return for select services transiting the Suez Canal, with initial westbound transits beginning in early 2026.",
                "CMA CGM reversed course on Suez returns, rerouting major services back around the Cape of Good Hope due to renewed regional instability concerns.",
                "Most other carriers remain cautious, with phased return plans contingent on sustained ceasefire and maritime security guarantees.",
            ],
            "data_points": {
                "maersk_status": "Partial return announced",
                "cma_cgm_status": "Reversed to Cape routing",
                "others_status": "Cautious / planning phased return",
            },
        },
        "port_operations": {
            "title": "Port Operations & Equipment Availability",
            "subtitle": "Asia port congestion and empty container challenges",
            "bullets": [
                "A return to Red Sea routing could cause vessel schedule skew and bunching at Asian ports, increasing quay density and reducing crane productivity.",
                "Empty container deficits in Asia remain a concern as repositioning patterns shift with rerouted trade flows.",
                "Full warehouses at destination ports compound the challenge, with storage capacity constraints extending dwell times.",
            ],
            "data_points": {
                "asia_congestion": "Elevated risk if Suez reopens",
                "equipment_status": "Empty deficit in Asia",
                "timeliness_trend": "Improving from Q4 2025 peak congestion",
            },
        },
        "fleet_capacity": {
            "title": f"Top Carrier Fleet Capacity Growth",
            "subtitle": "Fleet expansion and market positioning in 2025",
            "bullets": [
                "Top twelve carriers expanded combined capacity by approximately 7.3% (2.14 Mteu) over the past 12 months, led by MSC with 11.7% growth.",
                "PIL and HMM showed the highest percentage growth (13.4% and 12.8% respectively), while Evergreen and Wan Hai also expanded significantly.",
                "Maersk, Hapag-Lloyd, and ONE grew below market average. ZIM was the only major carrier to reduce capacity (-10.7%).",
            ],
            "data_points": {
                "total_growth": "~7.3% YoY",
                "top_grower": "MSC (+11.7%, 831K TEU)",
                "capacity_reduction": "ZIM (-10.7%)",
            },
        },
        "overcapacity": {
            "title": "Overcapacity Is Looming",
            "subtitle": "New vessel deliveries will pressure rates long-term",
            "bullets": [
                f"Fleet capacity growth projected at +5% in 2026, accelerating to +9.5% in 2027 and approximately 10% in 2028.",
                "Record orderbook deliveries will outpace demand growth, creating structural overcapacity that should put downward pressure on freight rates.",
                f"For {client_name or 'shippers'}, this presents an opportunity to lock in favorable long-term contract rates in upcoming RFP seasons.",
            ],
            "data_points": {
                "2026_growth": "+5%",
                "2027_growth": "+9.5%",
                "2028_growth": "~10%",
            },
        },
        "schedule_reliability": {
            "title": "Schedule Reliability",
            "subtitle": "Global on-time performance and alliance comparisons",
            "bullets": [
                "Global schedule reliability has stabilized around 60% in 2025, a significant improvement from pandemic-era lows but still below pre-2020 norms of 75-80%.",
                "Alliance performance varies significantly by trade lane, with Asia-North America routes showing the most volatility due to port congestion and weather disruptions.",
                "Gemini Cooperation (Maersk/Hapag) and Ocean Alliance carriers tend to lead reliability metrics on major East-West lanes.",
            ],
            "data_points": {
                "global_reliability": "~60%",
                "best_alliance": "Gemini Cooperation",
                "worst_lane": "Asia-NAEC (weather/congestion)",
            },
        },
        "action_items": {
            "title": "Strategic Ocean Action Items",
            "subtitle": f"Recommended priorities for {client_name or 'your organization'}",
            "bullets": [
                "Audit & diversify: Review carrier/alliance concentration. Reallocate volumes to ensure you are not overly reliant on a single network for the 2026 season.",
                'Establish "Plan B" routes: Finalize and vet alternative gateways, specifically U.S. West Coast and Southern Europe, to insulate against Suez Canal transition shocks.',
                "Finalize RFP requirements: Update RFP templates to include mode-specific volatility clauses and require partners to demonstrate proactive tariff mitigation expertise.",
                "Risk mapping: Complete a regional supplier landscape analysis to identify infrastructure and labor vulnerabilities in your Southeast Asia transition.",
            ],
        },
    }


def generate_slide_content(
    collected_data: dict,
    client_name: str = "",
    quarter: str = "",
    trade_lanes: str = "",
) -> dict:
    """Generate slide content, trying Claude first then falling back to templates.

    Returns a dict with 7 slide keys, each containing title, subtitle, bullets,
    and optionally data_points.
    """
    if not quarter:
        now = datetime.now()
        q = (now.month - 1) // 3 + 1
        quarter = f"Q{q} {now.year}"

    # Try Claude API first
    content = generate_content_with_claude(collected_data, client_name, quarter, trade_lanes)

    if content is not None:
        return content

    # Fallback to template-based content
    return generate_fallback_content(client_name, quarter, trade_lanes)
