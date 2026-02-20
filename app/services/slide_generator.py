"""
PPTX slide generator for QBR Market Updates section.

Generates professional slides matching the Flexport QBR style:
- 16:9 widescreen format (13.333 x 7.5 inches)
- Clean, corporate styling with Flexport-inspired color palette
- Section title slide + 7 content slides
"""

import os
from datetime import datetime
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION

from app.config import OUTPUT_DIR


# ---------------------------------------------------------------------------
# Color palette (inspired by Flexport QBR)
# ---------------------------------------------------------------------------
COLOR_DARK = RGBColor(0x1B, 0x2A, 0x4A)      # Dark navy for text
COLOR_ACCENT = RGBColor(0x3B, 0x82, 0xF6)     # Blue accent
COLOR_LIGHT_BG = RGBColor(0xE8, 0xEC, 0xF1)   # Light gray-blue background
COLOR_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
COLOR_GRAY = RGBColor(0x64, 0x74, 0x8B)       # Muted gray for subtitles
COLOR_GREEN = RGBColor(0x10, 0xB9, 0x81)      # Green for positive metrics
COLOR_RED = RGBColor(0xEF, 0x44, 0x44)        # Red for alerts
COLOR_ORANGE = RGBColor(0xF5, 0x9E, 0x0B)     # Orange for warnings
COLOR_BG_DARK = RGBColor(0x0F, 0x17, 0x2A)    # Dark slide background

SLIDE_WIDTH = Inches(13.333)
SLIDE_HEIGHT = Inches(7.5)


def _set_slide_bg(slide, color):
    """Set solid background color for a slide."""
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_text_box(slide, left, top, width, height, text, font_size=18,
                  color=COLOR_DARK, bold=False, alignment=PP_ALIGN.LEFT,
                  font_name="Calibri"):
    """Add a text box to a slide."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = alignment
    return txBox


def _add_section_label(slide, text):
    """Add the small blue section label at top-left (e.g., 'MARKET UPDATE | OCEAN FREIGHT')."""
    _add_text_box(
        slide,
        Inches(0.7), Inches(0.4), Inches(6), Inches(0.4),
        text,
        font_size=10, color=COLOR_ACCENT, bold=True,
    )


def _add_slide_title(slide, title, top=None):
    """Add main slide title."""
    if top is None:
        top = Inches(0.75)
    _add_text_box(
        slide,
        Inches(0.7), top, Inches(10), Inches(0.8),
        title,
        font_size=28, color=COLOR_DARK, bold=True,
    )


def _add_subtitle(slide, subtitle, top=None):
    """Add slide subtitle."""
    if top is None:
        top = Inches(1.5)
    _add_text_box(
        slide,
        Inches(0.7), top, Inches(10), Inches(0.5),
        subtitle,
        font_size=14, color=COLOR_GRAY,
    )


def _add_bullets(slide, bullets, left=None, top=None, width=None, font_size=14):
    """Add bullet points to a slide."""
    if left is None:
        left = Inches(0.7)
    if top is None:
        top = Inches(2.2)
    if width is None:
        width = Inches(5.5)

    height = Inches(0.45) * len(bullets) + Inches(0.5)
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True

    for i, bullet in enumerate(bullets):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = bullet
        p.font.size = Pt(font_size)
        p.font.color.rgb = COLOR_DARK
        p.font.name = "Calibri"
        p.space_after = Pt(8)
        p.level = 0
        # Add bullet character
        p.text = f"\u2022  {bullet}"

    return txBox


def _add_data_callout(slide, label, value, left, top, width=Inches(3),
                      height=Inches(1.2), value_color=COLOR_ACCENT):
    """Add a data callout box (label + large value)."""
    # Background shape
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height,
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = COLOR_WHITE
    shape.line.fill.background()

    # Add shadow effect via shape properties
    shape.shadow.inherit = False

    # Label
    _add_text_box(
        slide,
        left + Inches(0.2), top + Inches(0.15), width - Inches(0.4), Inches(0.3),
        label,
        font_size=10, color=COLOR_GRAY, bold=False,
    )

    # Value
    _add_text_box(
        slide,
        left + Inches(0.2), top + Inches(0.5), width - Inches(0.4), Inches(0.5),
        value,
        font_size=20, color=value_color, bold=True,
    )


def _add_page_number(slide, number):
    """Add page number at bottom-right."""
    _add_text_box(
        slide,
        Inches(12.3), Inches(7.0), Inches(0.8), Inches(0.3),
        str(number),
        font_size=10, color=COLOR_GRAY, alignment=PP_ALIGN.RIGHT,
    )


def _add_source_text(slide, source_text, bottom=None):
    """Add source attribution at bottom of slide."""
    if bottom is None:
        bottom = Inches(6.8)
    _add_text_box(
        slide,
        Inches(0.7), bottom, Inches(8), Inches(0.3),
        f"Sources: {source_text}",
        font_size=8, color=COLOR_GRAY,
    )


def _add_headline_box(slide, title, headlines, left, top, width=Inches(5.5),
                       height=Inches(4.0)):
    """Render a styled box with a title + headline bullet items in the chart area.

    Used as a replacement for empty charts when structured data is unavailable
    but qualitative headlines exist.
    """
    # Light blue-gray background box
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height,
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor(0xF0, 0xF4, 0xF8)  # Light blue-gray
    shape.line.color.rgb = RGBColor(0xD0, 0xD8, 0xE4)
    shape.line.width = Pt(1)

    # Accent-colored title
    _add_text_box(
        slide,
        left + Inches(0.25), top + Inches(0.2), width - Inches(0.5), Inches(0.4),
        title,
        font_size=12, color=COLOR_ACCENT, bold=True,
    )

    # Headline bullets (compact 10pt text)
    display_headlines = headlines[:4]  # Max 4 items
    if display_headlines:
        bullet_top = top + Inches(0.65)
        txBox = slide.shapes.add_textbox(
            left + Inches(0.25), bullet_top,
            width - Inches(0.5), height - Inches(0.85),
        )
        tf = txBox.text_frame
        tf.word_wrap = True

        for i, headline in enumerate(display_headlines):
            if i == 0:
                p = tf.paragraphs[0]
            else:
                p = tf.add_paragraph()
            # Truncate long headlines
            display_text = headline[:120] + ("..." if len(headline) > 120 else "")
            p.text = f"\u2022  {display_text}"
            p.font.size = Pt(10)
            p.font.color.rgb = COLOR_DARK
            p.font.name = "Calibri"
            p.space_after = Pt(6)


# ---------------------------------------------------------------------------
# Individual slide builders
# ---------------------------------------------------------------------------

def _build_section_title_slide(prs, client_name, quarter):
    """Slide 1: Section title 'Market Updates'."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank layout
    _set_slide_bg(slide, COLOR_LIGHT_BG)

    _add_text_box(
        slide,
        Inches(0.7), Inches(2.5), Inches(8), Inches(1.5),
        "Market Updates",
        font_size=48, color=COLOR_DARK, bold=True,
    )

    # Decorative accent bar
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(0.7), Inches(4.2), Inches(2), Inches(0.06),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = COLOR_ACCENT
    shape.line.fill.background()

    # Subtitle with quarter and date
    _add_text_box(
        slide,
        Inches(0.7), Inches(4.5), Inches(6), Inches(0.5),
        f"{quarter} Review  |  {client_name}" if client_name else f"{quarter} Review",
        font_size=16, color=COLOR_GRAY,
    )


def _build_trade_flows_slide(prs, content, page_num, extracted_data=None):
    """Slide 2: Trade Flows Are Reshaping."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("trade_flows", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Trade Flows Are Reshaping"))
    _add_subtitle(slide, data.get("subtitle", ""))
    _add_bullets(slide, data.get("bullets", []), width=Inches(5.5))

    # Data callouts on the right side
    dp = data.get("data_points", {})
    if dp:
        callout_left = Inches(7.5)
        _add_data_callout(
            slide, "NA Import Trend",
            dp.get("na_import_trend", "N/A"),
            callout_left, Inches(2.2),
            value_color=COLOR_RED,
        )
        _add_data_callout(
            slide, "Global Trade Trend",
            dp.get("global_trade_trend", "N/A"),
            callout_left, Inches(3.7),
            value_color=COLOR_GREEN,
        )
        _add_data_callout(
            slide, "Tariff Impact",
            dp.get("tariff_impact", "N/A"),
            callout_left, Inches(5.2),
            value_color=COLOR_ORANGE,
        )

    _add_source_text(slide, "Container Statistics, Market Analysis")
    _add_page_number(slide, page_num)


def _build_red_sea_slide(prs, content, page_num, extracted_data=None):
    """Slide 3: Red Sea / Suez Canal Situation."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("red_sea", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Red Sea / Suez Canal Update"))
    _add_subtitle(slide, data.get("subtitle", ""))

    # Carrier status boxes instead of just bullets
    dp = data.get("data_points", {})
    carriers = [
        ("Maersk", dp.get("maersk_status", "N/A"), COLOR_GREEN),
        ("CMA CGM", dp.get("cma_cgm_status", "N/A"), COLOR_RED),
        ("Others", dp.get("others_status", "N/A"), COLOR_ORANGE),
    ]

    for i, (carrier, status, color) in enumerate(carriers):
        left = Inches(0.7) + Inches(4.2) * i
        top = Inches(2.2)

        # Carrier name box
        shape = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE,
            left, top, Inches(3.8), Inches(1.5),
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = COLOR_WHITE
        shape.line.color.rgb = color
        shape.line.width = Pt(2)

        _add_text_box(
            slide,
            left + Inches(0.2), top + Inches(0.15), Inches(3.4), Inches(0.35),
            carrier,
            font_size=16, color=COLOR_DARK, bold=True,
        )
        _add_text_box(
            slide,
            left + Inches(0.2), top + Inches(0.6), Inches(3.4), Inches(0.7),
            status,
            font_size=12, color=COLOR_GRAY,
        )

    # Bullets below
    _add_bullets(
        slide, data.get("bullets", []),
        top=Inches(4.2), width=Inches(12),
    )

    _add_source_text(slide, "Alphaliner, Drewry, MarineTraffic, Industry Reports")
    _add_page_number(slide, page_num)


def _build_port_operations_slide(prs, content, page_num, extracted_data=None):
    """Slide 4: Port Operations & Equipment Availability."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("port_operations", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Port Operations & Equipment Availability"))
    _add_subtitle(slide, data.get("subtitle", ""))
    _add_bullets(slide, data.get("bullets", []), width=Inches(5.5))

    # Impact flow diagram as text callouts
    dp = data.get("data_points", {})
    if dp:
        # Right side callouts
        callout_left = Inches(7.5)
        _add_data_callout(
            slide, "Asia Congestion",
            dp.get("asia_congestion", "N/A"),
            callout_left, Inches(2.2),
            value_color=COLOR_ORANGE,
        )
        _add_data_callout(
            slide, "Equipment Status",
            dp.get("equipment_status", "N/A"),
            callout_left, Inches(3.7),
            value_color=COLOR_RED,
        )
        _add_data_callout(
            slide, "Timeliness Trend",
            dp.get("timeliness_trend", "N/A"),
            callout_left, Inches(5.2),
            value_color=COLOR_GREEN,
        )

    _add_source_text(slide, "Industry Reports, Port Authority Data")
    _add_page_number(slide, page_num)


def _build_fleet_capacity_slide(prs, content, page_num, extracted_data=None):
    """Slide 5: Top Carrier Fleet Capacity Growth — with bar chart."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("fleet_capacity", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Top Carrier Fleet Capacity Growth"))
    _add_subtitle(slide, data.get("subtitle", ""))
    _add_bullets(slide, data.get("bullets", []),
                 left=Inches(0.7), top=Inches(2.2), width=Inches(5.5))

    # Build chart data from extracted carrier capacity data
    chart_categories = []
    chart_values = []
    ed = extracted_data or {}
    cc = ed.get("carrier_capacity", {})
    carriers = cc.get("carriers", [])

    if carriers:
        # Use real extracted data — only include carriers with growth data
        carriers_with_growth = [c for c in carriers if c.get("growth_pct") is not None]
        # Sort by growth descending for visual clarity
        carriers_with_growth.sort(key=lambda c: c["growth_pct"], reverse=True)
        for c in carriers_with_growth:
            chart_categories.append(c["name"])
            chart_values.append(c["growth_pct"])

    has_chart_data = bool(chart_categories)

    # Get headlines for fallback
    cc_headlines = cc.get("headlines", [])

    if has_chart_data:
        # Render real chart
        try:
            from pptx.chart.data import CategoryChartData
            chart_data_obj = CategoryChartData()
            chart_data_obj.categories = chart_categories
            chart_data_obj.add_series("% Growth", tuple(chart_values))

            chart_frame = slide.shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED,
                Inches(7), Inches(2.0), Inches(5.8), Inches(4.2),
                chart_data_obj,
            )
            chart = chart_frame.chart
            chart.has_legend = False

            plot = chart.plots[0]
            series = plot.series[0]
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = COLOR_ACCENT

            chart.value_axis.has_title = False
            chart.category_axis.tick_labels.font.size = Pt(8)
            chart.value_axis.tick_labels.font.size = Pt(8)

        except Exception as e:
            print(f"[slide_generator] Chart creation failed: {e}")
            dp = data.get("data_points", {})
            if dp:
                _add_data_callout(
                    slide, "Total Growth", dp.get("total_growth", "N/A"),
                    Inches(7.5), Inches(2.5), value_color=COLOR_GREEN,
                )
                _add_data_callout(
                    slide, "Top Grower", dp.get("top_grower", "N/A"),
                    Inches(7.5), Inches(4.0), value_color=COLOR_ACCENT,
                )
    elif cc_headlines:
        # No chart data — render headline summary box instead
        _add_headline_box(
            slide,
            "Carrier Fleet News & Developments",
            cc_headlines,
            Inches(7), Inches(2.0), Inches(5.8), Inches(4.2),
        )
    else:
        # No chart data and no headlines — show data point callouts
        dp = data.get("data_points", {})
        if dp:
            _add_data_callout(
                slide, "Total Growth", dp.get("total_growth", "N/A"),
                Inches(7.5), Inches(2.5), value_color=COLOR_GREEN,
            )
            _add_data_callout(
                slide, "Top Grower", dp.get("top_grower", "N/A"),
                Inches(7.5), Inches(4.0), value_color=COLOR_ACCENT,
            )

    _add_source_text(slide, "Alphaliner, Container News")
    _add_page_number(slide, page_num)


def _build_overcapacity_slide(prs, content, page_num, extracted_data=None):
    """Slide 6: Overcapacity Outlook with large year callouts."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("overcapacity", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Overcapacity Is Looming"))
    _add_subtitle(slide, data.get("subtitle", ""))

    dp = data.get("data_points", {})

    # Large year + growth callouts — use extracted data via data_points from content
    # (ai_content already populated these from extracted_data)
    years = [
        ("2026:", dp.get("2026_growth", "Data pending")),
        ("2027:", dp.get("2027_growth", "Data pending")),
        ("2028:", dp.get("2028_growth", "Data pending")),
    ]

    # Determine if values are real numbers (start with + or ~) vs qualitative text
    def _is_real_value(val):
        return val and (val.startswith("+") or val.startswith("~") or val[0].isdigit())

    for i, (year_label, growth) in enumerate(years):
        top = Inches(2.2) + Inches(1.3) * i

        _add_text_box(
            slide,
            Inches(0.7), top, Inches(2.5), Inches(0.8),
            year_label,
            font_size=36, color=COLOR_DARK, bold=True,
        )
        # Green for real values, accent blue for qualitative text, gray only for true N/A
        if _is_real_value(growth):
            value_color = COLOR_GREEN
            value_size = 36
        elif growth and growth != "N/A":
            value_color = COLOR_ACCENT
            value_size = 20  # Smaller for qualitative text
        else:
            value_color = COLOR_GRAY
            value_size = 36
        _add_text_box(
            slide,
            Inches(3.2), top, Inches(3), Inches(0.8),
            growth,
            font_size=value_size, color=value_color, bold=True,
        )

    # Bullets on right side
    _add_bullets(
        slide, data.get("bullets", []),
        left=Inches(7), top=Inches(2.2), width=Inches(5.8),
    )

    # Delivery chart — use extracted delivery projections if available
    ed = extracted_data or {}
    oc = ed.get("overcapacity", {})
    delivery_projections = oc.get("delivery_projections", [])
    oc_headlines = oc.get("headlines", [])

    if delivery_projections and len(delivery_projections) >= 2:
        # Render real delivery chart
        try:
            from pptx.chart.data import CategoryChartData
            chart_data_obj = CategoryChartData()
            chart_data_obj.categories = [str(y) for y, _ in delivery_projections]
            chart_data_obj.add_series("Deliveries (Mteu)", tuple(v for _, v in delivery_projections))

            chart_frame = slide.shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED,
                Inches(7), Inches(4.5), Inches(5.5), Inches(2.5),
                chart_data_obj,
            )
            chart = chart_frame.chart
            chart.has_legend = False
            series = chart.plots[0].series[0]
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = COLOR_DARK
            chart.category_axis.tick_labels.font.size = Pt(7)
            chart.value_axis.tick_labels.font.size = Pt(7)
        except Exception:
            pass
    elif oc_headlines:
        # No delivery data — render headline box in chart area
        _add_headline_box(
            slide,
            "Orderbook & Delivery Outlook",
            oc_headlines,
            Inches(7), Inches(4.5), Inches(5.5), Inches(2.5),
        )

    _add_source_text(slide, "Alphaliner, Container News")
    _add_page_number(slide, page_num)


def _build_schedule_reliability_slide(prs, content, page_num, extracted_data=None):
    """Slide 7: Schedule Reliability."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = content.get("schedule_reliability", {})

    _add_section_label(slide, "MARKET UPDATE  |  OCEAN FREIGHT")
    _add_slide_title(slide, data.get("title", "Schedule Reliability"))
    _add_subtitle(slide, data.get("subtitle", ""))

    # Build chart from extracted historical data if available
    ed = extracted_data or {}
    sr = ed.get("schedule_reliability", {})
    historical = sr.get("historical", [])
    sr_headlines = sr.get("headlines", [])

    if historical and len(historical) >= 3:
        # Render real chart with monthly/yearly data
        try:
            from pptx.chart.data import CategoryChartData
            chart_data_obj = CategoryChartData()
            chart_data_obj.categories = [str(label) for label, _ in historical]
            chart_data_obj.add_series("Reliability %", tuple(p for _, p in historical))
            chart_title_text = f"Global Schedule Reliability ({historical[0][0]}-{historical[-1][0]})"

            chart_frame = slide.shapes.add_chart(
                XL_CHART_TYPE.COLUMN_CLUSTERED,
                Inches(0.7), Inches(2.2), Inches(5.5), Inches(4.0),
                chart_data_obj,
            )
            chart = chart_frame.chart
            chart.has_legend = False
            chart.has_title = True
            chart.chart_title.text_frame.paragraphs[0].text = chart_title_text
            chart.chart_title.text_frame.paragraphs[0].font.size = Pt(10)

            series = chart.plots[0].series[0]
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = COLOR_ACCENT
            chart.category_axis.tick_labels.font.size = Pt(8)
            chart.value_axis.tick_labels.font.size = Pt(8)
        except Exception:
            pass
    elif sr_headlines:
        # No chart data — render headline box with reliability trend info
        _add_headline_box(
            slide,
            "Schedule Reliability Trends",
            sr_headlines,
            Inches(0.7), Inches(2.2), Inches(5.5), Inches(4.0),
        )

    # Bullets on right
    _add_bullets(
        slide, data.get("bullets", []),
        left=Inches(7), top=Inches(2.2), width=Inches(5.8),
    )

    # Data callouts
    dp = data.get("data_points", {})
    if dp:
        _add_data_callout(
            slide, "Global Reliability",
            dp.get("global_reliability", "N/A"),
            Inches(7), Inches(5.2), value_color=COLOR_ACCENT,
        )
        _add_data_callout(
            slide, "Best Alliance",
            dp.get("best_alliance", "N/A"),
            Inches(10.2), Inches(5.2), value_color=COLOR_GREEN,
        )

    _add_source_text(slide, "Sea-Intelligence, Carrier Reports")
    _add_page_number(slide, page_num)


def _build_action_items_slide(prs, content, page_num, extracted_data=None):
    """Slide 8: Strategic Ocean Action Items (dark background)."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, COLOR_BG_DARK)
    data = content.get("action_items", {})

    _add_text_box(
        slide,
        Inches(0.7), Inches(0.8), Inches(8), Inches(1.2),
        data.get("title", "Strategic ocean\naction items"),
        font_size=36, color=COLOR_WHITE, bold=True,
    )

    bullets = data.get("bullets", [])
    top = Inches(2.5)
    for bullet in bullets:
        # Checkbox icon (unicode square)
        _add_text_box(
            slide,
            Inches(0.7), top, Inches(0.5), Inches(0.4),
            "\u2610",
            font_size=18, color=COLOR_WHITE, bold=False,
        )

        # Action text
        # Split at first colon for bold header
        if ":" in bullet:
            header, body = bullet.split(":", 1)
            txBox = slide.shapes.add_textbox(
                Inches(1.3), top, Inches(7), Inches(1.0),
            )
            tf = txBox.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]

            run_bold = p.add_run()
            run_bold.text = header + ":"
            run_bold.font.size = Pt(14)
            run_bold.font.color.rgb = COLOR_WHITE
            run_bold.font.bold = True
            run_bold.font.name = "Calibri"

            run_body = p.add_run()
            run_body.text = body
            run_body.font.size = Pt(14)
            run_body.font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)
            run_body.font.bold = False
            run_body.font.name = "Calibri"
        else:
            _add_text_box(
                slide,
                Inches(1.3), top, Inches(7), Inches(1.0),
                bullet,
                font_size=14, color=COLOR_WHITE,
            )

        top += Inches(1.15)

    _add_page_number(slide, page_num)


# ---------------------------------------------------------------------------
# Main generation function
# ---------------------------------------------------------------------------

def generate_pptx(
    content: dict,
    client_name: str = "",
    quarter: str = "",
    filename: str = "",
    extracted_data: dict = None,
) -> str:
    """Generate the Market Updates PPTX file.

    Args:
        content: Dict with 7 slide keys from ai_content.generate_slide_content()
        client_name: Client company name
        quarter: e.g. "Q1 2026"
        filename: Output filename (auto-generated if empty)
        extracted_data: Structured data from data_extractor.extract_all() for chart data

    Returns:
        Absolute path to the generated .pptx file
    """
    prs = Presentation()

    # Set slide dimensions to 16:9
    prs.slide_width = Emu(12192000)   # 13.333 inches
    prs.slide_height = Emu(6858000)   # 7.5 inches

    # Build slides — pass extracted_data to ALL slide builders
    _build_section_title_slide(prs, client_name, quarter)
    _build_trade_flows_slide(prs, content, 2, extracted_data=extracted_data)
    _build_red_sea_slide(prs, content, 3, extracted_data=extracted_data)
    _build_port_operations_slide(prs, content, 4, extracted_data=extracted_data)
    _build_fleet_capacity_slide(prs, content, 5, extracted_data=extracted_data)
    _build_overcapacity_slide(prs, content, 6, extracted_data=extracted_data)
    _build_schedule_reliability_slide(prs, content, 7, extracted_data=extracted_data)
    _build_action_items_slide(prs, content, 8, extracted_data=extracted_data)

    # Save
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_client = (client_name or "client").replace(" ", "_").replace("/", "_")
        safe_quarter = (quarter or "QBR").replace(" ", "_")
        filename = f"QBR_MarketUpdates_{safe_client}_{safe_quarter}_{ts}.pptx"

    filepath = os.path.join(OUTPUT_DIR, filename)
    prs.save(filepath)
    return filepath
