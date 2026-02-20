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
    extracted_data: dict = None,
) -> dict:
    """Generate template-based content when Claude API is unavailable.

    When extracted_data is provided, uses real scraped numbers instead of
    hardcoded values. Shows "N/A" or "Latest data pending" when extraction
    failed rather than using fake numbers.
    """
    now = datetime.now()
    year = now.year
    ed = extracted_data or {}

    # --- Trade Flows ---
    tf = ed.get("trade_flow_trends", {})
    fr = ed.get("freight_rates", {})
    ci = ed.get("client_intel", {})

    na_trend = tf.get("na_import_trend") or "Latest data pending"
    global_trend = tf.get("global_trade_trend") or "Latest data pending"
    tariff_impact = tf.get("tariff_impact") or "Latest data pending"
    volume_change = tf.get("volume_change_pct")

    # Build trade flow bullets from extracted data
    tf_bullets = []
    if global_trend != "Latest data pending":
        tf_bullets.append(global_trend)
    else:
        tf_bullets.append(f"Global container trade volumes show mixed signals heading into {year}, with Asia-origin shipments remaining resilient despite geopolitical headwinds.")

    if na_trend != "Latest data pending":
        tf_bullets.append(na_trend)
    else:
        tf_bullets.append("US-bound container import trends are being monitored — latest volume data pending from market sources.")

    if tariff_impact != "Latest data pending":
        tf_bullets.append(tariff_impact)
    else:
        tf_bullets.append(f"The tariff landscape continues to evolve, creating both risks and opportunities for {client_name or 'shippers'} — detailed impact analysis pending.")

    tf_data_points = {
        "na_import_trend": _format_pct(volume_change, "change") if volume_change else (na_trend[:40] if na_trend != "Latest data pending" else "Data pending"),
        "global_trade_trend": global_trend[:40] if global_trend != "Latest data pending" else "Data pending",
        "tariff_impact": tariff_impact[:40] if tariff_impact != "Latest data pending" else "Data pending",
    }

    # --- Red Sea ---
    rs = ed.get("red_sea_status", {})
    maersk_status = rs.get("maersk_status") or "Status pending"
    cma_status = rs.get("cma_cgm_status") or "Status pending"
    others_status = rs.get("others_status") or "Status pending"

    rs_bullets = []
    if maersk_status != "Status pending":
        rs_bullets.append(f"Maersk: {maersk_status}")
    else:
        rs_bullets.append("Maersk routing status — latest intelligence pending from market sources.")
    if cma_status != "Status pending":
        rs_bullets.append(f"CMA CGM: {cma_status}")
    else:
        rs_bullets.append("CMA CGM routing status — latest intelligence pending from market sources.")
    if others_status != "Status pending":
        rs_bullets.append(f"Other carriers: {others_status}")
    else:
        rs_bullets.append("Other carriers continue to monitor the situation, with routing decisions contingent on regional security developments.")

    # --- Port Operations ---
    pc = ed.get("port_congestion", {})
    congestion = pc.get("congestion_level") or "Data pending"
    equip_status = pc.get("equipment_status") or "Data pending"
    key_ports = pc.get("key_ports", [])
    dwell = pc.get("dwell_time_days")

    po_bullets = []
    if congestion != "Data pending":
        po_bullets.append(congestion)
    else:
        po_bullets.append("Port congestion levels are being monitored — latest data pending from market sources.")
    if equip_status != "Data pending":
        po_bullets.append(equip_status)
    else:
        po_bullets.append("Equipment availability status — latest data pending from market sources.")
    if key_ports:
        po_bullets.append(f"Key ports being monitored: {', '.join(key_ports[:5])}.")
    elif dwell:
        po_bullets.append(f"Average dwell time reported at approximately {dwell} days.")
    else:
        po_bullets.append("Storage capacity and dwell time trends are being tracked across major ports.")

    po_data_points = {
        "asia_congestion": congestion[:40] if congestion != "Data pending" else "Data pending",
        "equipment_status": equip_status[:40] if equip_status != "Data pending" else "Data pending",
        "timeliness_trend": f"~{dwell} days dwell" if dwell else "Data pending",
    }

    # --- Fleet Capacity ---
    cc = ed.get("carrier_capacity", {})
    carriers = cc.get("carriers", [])
    total_growth = cc.get("total_growth")
    top_grower = cc.get("top_grower")
    top_grower_pct = cc.get("top_grower_pct")
    reducer = cc.get("biggest_reducer")
    reducer_pct = cc.get("biggest_reducer_pct")

    fc_bullets = []
    if total_growth is not None and carriers:
        carrier_count = len(carriers)
        fc_bullets.append(f"Top {carrier_count} carriers show an average capacity growth of approximately {total_growth}% over the past 12 months{f', led by {top_grower}' if top_grower else ''}.")
    else:
        fc_bullets.append("Carrier fleet capacity data — latest figures pending from Alphaliner.")

    if carriers and len(carriers) >= 3:
        # Find carriers with above-average growth
        growing = [c for c in carriers if c.get("growth_pct") and c["growth_pct"] > (total_growth or 0)]
        if growing:
            names = ", ".join(c["name"] for c in growing[:3])
            fc_bullets.append(f"Above-average growth from: {names}.")
        else:
            fc_bullets.append("Growth rates vary across carriers — see chart for details.")
    else:
        fc_bullets.append("Detailed carrier-by-carrier growth data pending from Alphaliner Top 100.")

    if reducer and reducer_pct is not None:
        fc_bullets.append(f"{reducer} was notable for reducing capacity ({reducer_pct:+.1f}%).")
    else:
        fc_bullets.append("Most carriers continue fleet expansion, with limited reductions across the top operators.")

    fc_data_points = {
        "total_growth": f"~{total_growth}% YoY" if total_growth is not None else "Data pending",
        "top_grower": f"{top_grower} ({top_grower_pct:+.1f}%)" if top_grower and top_grower_pct is not None else "Data pending",
        "capacity_reduction": f"{reducer} ({reducer_pct:+.1f}%)" if reducer and reducer_pct is not None else "N/A",
    }

    # --- Overcapacity ---
    oc = ed.get("overcapacity", {})
    g26 = oc.get("growth_2026")
    g27 = oc.get("growth_2027")
    g28 = oc.get("growth_2028")

    oc_bullets = []
    if any([g26, g27, g28]):
        parts = []
        if g26 is not None:
            parts.append(f"+{g26}% in 2026")
        if g27 is not None:
            parts.append(f"+{g27}% in 2027")
        if g28 is not None:
            parts.append(f"~{g28}% in 2028")
        oc_bullets.append(f"Fleet capacity growth projected at {', '.join(parts)}.")
    else:
        oc_bullets.append("Fleet capacity growth projections — latest orderbook data pending from market sources.")

    orderbook_pct = oc.get("orderbook_pct_of_fleet")
    if orderbook_pct:
        oc_bullets.append(f"Current orderbook represents approximately {orderbook_pct}% of the existing fleet, signaling continued delivery pressure.")
    else:
        oc_bullets.append("Record orderbook deliveries are expected to outpace demand growth, creating structural overcapacity pressure on freight rates.")

    oc_bullets.append(f"For {client_name or 'shippers'}, this presents an opportunity to negotiate favorable long-term contract rates in upcoming RFP seasons.")

    oc_data_points = {
        "2026_growth": f"+{g26}%" if g26 is not None else "Data pending",
        "2027_growth": f"+{g27}%" if g27 is not None else "Data pending",
        "2028_growth": f"~{g28}%" if g28 is not None else "Data pending",
    }

    # --- Schedule Reliability ---
    sr = ed.get("schedule_reliability", {})
    global_rel = sr.get("global_reliability_pct")
    best_alliance = sr.get("best_alliance")
    best_carrier = sr.get("best_carrier")
    yoy_change = sr.get("yoy_change")

    sr_bullets = []
    if global_rel is not None:
        sr_bullets.append(f"Global schedule reliability currently stands at approximately {global_rel}%, {'an improvement from pandemic-era lows but still below pre-2020 norms.' if global_rel < 75 else 'approaching pre-pandemic norms.'}")
    else:
        sr_bullets.append("Global schedule reliability data — latest figures pending from Sea-Intelligence.")

    if yoy_change:
        sr_bullets.append(yoy_change)
    else:
        sr_bullets.append("Alliance performance varies by trade lane, with Asia-North America routes showing the most volatility.")

    if best_alliance:
        sr_bullets.append(f"{best_alliance} carriers tend to lead reliability metrics on major East-West lanes.")
    elif best_carrier:
        sr_bullets.append(f"{best_carrier} leads carrier reliability metrics in the latest reporting period.")
    else:
        sr_bullets.append("Carrier reliability rankings pending from Sea-Intelligence — data will be updated in the next reporting cycle.")

    sr_data_points = {
        "global_reliability": f"~{global_rel}%" if global_rel is not None else "Data pending",
        "best_alliance": best_alliance or (best_carrier or "Data pending"),
        "worst_lane": "Data pending",
    }

    # --- Action Items (tailored to client) ---
    client = ci
    origins = client.get("top_origins", [])
    ports = client.get("top_ports", [])
    industry = client.get("industry")

    action_bullets = [
        "Audit & diversify: Review carrier/alliance concentration. Reallocate volumes to reduce reliance on a single network for the upcoming contract season.",
    ]

    if ports:
        port_str = " and ".join(ports[:2])
        action_bullets.append(f'Establish "Plan B" routes: Evaluate alternative gateways beyond {port_str} to insulate against disruption at primary ports.')
    else:
        action_bullets.append('Establish "Plan B" routes: Finalize and vet alternative gateways to insulate against Suez Canal transition shocks or port congestion.')

    action_bullets.append("Finalize RFP requirements: Update RFP templates to include volatility clauses and require partners to demonstrate proactive tariff mitigation expertise.")

    if origins:
        origin_str = ", ".join(origins[:3])
        action_bullets.append(f"Supply chain risk mapping: Assess infrastructure and labor vulnerabilities across your key origin markets ({origin_str}).")
    else:
        action_bullets.append("Risk mapping: Complete a regional supplier landscape analysis to identify infrastructure and labor vulnerabilities.")

    return {
        "trade_flows": {
            "title": "Trade Flows Are Reshaping",
            "subtitle": f"Global trade dynamics impacting {trade_lanes or 'Asia-US/EU routes'}",
            "bullets": tf_bullets,
            "data_points": tf_data_points,
        },
        "red_sea": {
            "title": "Red Sea / Suez Canal Situation Update",
            "subtitle": "Carrier response to Houthi disruption and potential normalization",
            "bullets": rs_bullets,
            "data_points": {
                "maersk_status": maersk_status[:60] if maersk_status != "Status pending" else "Status pending",
                "cma_cgm_status": cma_status[:60] if cma_status != "Status pending" else "Status pending",
                "others_status": others_status[:60] if others_status != "Status pending" else "Status pending",
            },
        },
        "port_operations": {
            "title": "Port Operations & Equipment Availability",
            "subtitle": "Congestion and equipment at key ports",
            "bullets": po_bullets,
            "data_points": po_data_points,
        },
        "fleet_capacity": {
            "title": "Top Carrier Fleet Capacity Growth",
            "subtitle": f"Fleet expansion and market positioning in {year}",
            "bullets": fc_bullets,
            "data_points": fc_data_points,
        },
        "overcapacity": {
            "title": "Overcapacity Outlook",
            "subtitle": "New vessel deliveries and rate implications",
            "bullets": oc_bullets,
            "data_points": oc_data_points,
        },
        "schedule_reliability": {
            "title": "Schedule Reliability",
            "subtitle": "Global on-time performance and alliance comparisons",
            "bullets": sr_bullets,
            "data_points": sr_data_points,
        },
        "action_items": {
            "title": "Strategic Ocean Action Items",
            "subtitle": f"Recommended priorities for {client_name or 'your organization'}",
            "bullets": action_bullets,
        },
    }


def _format_pct(value, label=""):
    """Format a percentage value for display."""
    if value is None:
        return "Data pending"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.1f}% {label}".strip()


def generate_slide_content(
    collected_data: dict,
    client_name: str = "",
    quarter: str = "",
    trade_lanes: str = "",
    extracted_data: dict = None,
) -> dict:
    """Generate slide content, trying Claude first then falling back to templates.

    Args:
        collected_data: Raw scraped data from data_collector.collect_all()
        client_name: Client company name
        quarter: e.g. "Q1 2026"
        trade_lanes: e.g. "Asia to US West Coast"
        extracted_data: Structured data from data_extractor.extract_all()

    Returns a dict with 7 slide keys, each containing title, subtitle, bullets,
    and optionally data_points.
    """
    if not quarter:
        now = datetime.now()
        q = (now.month - 1) // 3 + 1
        quarter = f"Q{q} {now.year}"

    # Extract data if not already provided
    if extracted_data is None:
        from app.services.data_extractor import extract_all
        extracted_data = extract_all(collected_data, client_name=client_name)

    # Try Claude API first
    content = generate_content_with_claude(collected_data, client_name, quarter, trade_lanes)

    if content is not None:
        return content

    # Fallback to template-based content using extracted data
    return generate_fallback_content(client_name, quarter, trade_lanes, extracted_data=extracted_data)
