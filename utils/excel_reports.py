"""
utils/excel_reports.py
Generates styled Excel files from AI-produced markdown and JSON reports.
Called by: content_calendar, analytics, and mentor agents.
"""
import re
import json
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

# ── Style constants ──────────────────────────────────────────────────────────
_DARK_BLUE  = "1E3A5F"
_MED_BLUE   = "2E75B6"
_DARK_RED   = "C0392B"
_PURPLE     = "7B68EE"
_DARK_GREEN = "1E8449"
_ORANGE     = "E67E22"
_GRAY       = "F5F5F5"
_WHITE      = "FFFFFF"

_PILLAR_FILL = {
    "educational":   "D6E4F0",
    "entertaining":  "D5F5E3",
    "inspirational": "FDF2D0",
    "promotional":   "FADBD8",
}

_WEEK_FILLS = ["3D6BC4", "2E75B6", "1F618D", "154360"]


# ── Low-level helpers ─────────────────────────────────────────────────────────

def _thin():
    s = Side(style="thin")
    return Border(left=s, right=s, top=s, bottom=s)

def _f(hex_color: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_color)

def _init(ws):
    ws.sheet_view.showGridLines = False

def _widths(ws, d: dict):
    for col, w in d.items():
        ws.column_dimensions[col].width = w

def _title(ws, text: str, span: int, row: int = 1, fill: str = _DARK_BLUE, size: int = 14) -> int:
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(bold=True, color=_WHITE, size=size)
    cell.fill = _f(fill)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    if span > 1:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    ws.row_dimensions[row].height = 36
    return row + 2  # leave blank row after title

def _section(ws, row: int, text: str, span: int, fill: str = _MED_BLUE) -> int:
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(bold=True, color=_WHITE, size=11)
    cell.fill = _f(fill)
    cell.alignment = Alignment(horizontal="left", vertical="center")
    if span > 1:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    ws.row_dimensions[row].height = 20
    return row + 1

def _hrow(ws, row: int, cols: list, fill: str = _MED_BLUE) -> int:
    for c, val in enumerate(cols, 1):
        cell = ws.cell(row=row, column=c, value=val)
        cell.fill = _f(fill)
        cell.font = Font(bold=True, color=_WHITE)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _thin()
    ws.row_dimensions[row].height = 22
    return row + 1

def _drow(ws, row: int, vals: list, alt: bool = False, bold_cols: list = None,
          pfill: str = None, height: int = 22) -> int:
    fill_hex = pfill or (_GRAY if alt else _WHITE)
    for c, val in enumerate(vals, 1):
        cell = ws.cell(row=row, column=c, value=val)
        cell.fill = _f(fill_hex)
        cell.font = Font(bold=bool(bold_cols and c in bold_cols))
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = _thin()
    ws.row_dimensions[row].height = height
    return row + 1

def _text(ws, row: int, text: str, span: int, height: int = None,
          italic: bool = False, fill: str = None) -> int:
    cell = ws.cell(row=row, column=1, value=text)
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell.font = Font(italic=italic)
    if fill:
        cell.fill = _f(fill)
    if span > 1:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    ws.row_dimensions[row].height = height or max(30, min(150, len(text) // 4 + 18))
    return row + 1

def _kv(ws, row: int, key: str, val: str, span: int = 2) -> int:
    ws.cell(row=row, column=1, value=key).font = Font(bold=True)
    c = ws.cell(row=row, column=2, value=str(val))
    c.alignment = Alignment(wrap_text=True, vertical="top")
    if span > 2:
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=span)
    ws.row_dimensions[row].height = max(18, min(80, len(str(val)) // 5 + 18))
    return row + 1

def _table(ws, row: int, headers: list, rows: list,
           hfill: str = _MED_BLUE, pillar_col: int = None) -> int:
    row = _hrow(ws, row, headers, hfill)
    for i, r in enumerate(rows):
        fill_hex = None
        if pillar_col and len(r) >= pillar_col:
            fill_hex = _PILLAR_FILL.get(r[pillar_col - 1].lower(), _WHITE)
        for c, val in enumerate(r, 1):
            cell = ws.cell(row=row, column=c, value=val)
            cell.fill = _f(fill_hex if fill_hex else (_GRAY if i % 2 else _WHITE))
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.border = _thin()
        ws.row_dimensions[row].height = 24
        row += 1
    return row


# ── Markdown parsers ──────────────────────────────────────────────────────────

def _get(md: str, pattern: str) -> str:
    """Extract text between a ## heading containing pattern and the next ##."""
    rx = rf'##[^\n]*{pattern}[^\n]*\n(.*?)(?=\n##|\Z)'
    m = re.search(rx, md, re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else ""

def _tables(text: str) -> list:
    """Return list of (headers, rows) for all markdown tables in text."""
    result = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith('|') and '|' in lines[i]:
            block = []
            while i < len(lines) and '|' in lines[i]:
                block.append(lines[i].strip())
                i += 1
            if len(block) >= 2:
                heads = [h.strip() for h in block[0].split('|')[1:-1]]
                rows = []
                for ln in block[2:]:
                    if re.match(r'^\|[-| :]+\|$', ln):
                        continue
                    cells = [c.strip() for c in ln.split('|')[1:-1]]
                    if any(c for c in cells):
                        rows.append(cells)
                if heads:
                    result.append((heads, rows))
        else:
            i += 1
    return result

def _clean(text: str) -> str:
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'^#+\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^[-*]\s+', '• ', text, flags=re.MULTILINE)
    return text.strip()


# ═════════════════════════════════════════════════════════════════════════════
# 1. MONTHLY PLAN
# ═════════════════════════════════════════════════════════════════════════════

def monthly_plan_to_excel(brand_slug: str, md_text: str, month_str: str = "") -> str:
    wb = openpyxl.Workbook()

    brand_name = brand_slug.replace("-", " ").title()
    m = re.search(r'## Brand:\s*(.+)', md_text)
    if m: brand_name = m.group(1).strip()
    month_label = month_str
    m = re.search(r'MONTHLY CONTENT PLAN\s*[—–-]\s*(.+)', md_text)
    if m: month_label = m.group(1).strip()

    # ── Sheet 1: Overview ─────────────────────────────────────────────────────
    ws1 = wb.active; ws1.title = "Overview"; _init(ws1)
    _widths(ws1, {"A": 22, "B": 55, "C": 22, "D": 22})
    cur = _title(ws1, f"MONTHLY CONTENT PLAN — {month_label}  |  {brand_name.upper()}", 4)

    m_j = re.search(r'## Month (\d+) of brand journey', md_text)
    m_g = re.search(r'## Generated:\s*(.+)', md_text)
    for k, v in [("Brand", brand_name), ("Month", month_label),
                 ("Brand Journey Month", m_j.group(1) if m_j else ""),
                 ("Generated", m_g.group(1).strip() if m_g else "")]:
        if v:
            ws1.cell(row=cur, column=1, value=k).font = Font(bold=True)
            ws1.cell(row=cur, column=2, value=v)
            ws1.row_dimensions[cur].height = 18
            cur += 1
    cur += 1

    theme_raw = _get(md_text, r'MONTH THEME AND FOCUS')
    prio_m = re.search(r'\*\*Month \d+ Priority:\*\*\s*(.+)', theme_raw)
    priority = prio_m.group(1).strip() if prio_m else ""
    theme_clean = _clean(re.sub(r'\*\*Month \d+ Priority:\*\*.+', '', theme_raw).strip())

    cur = _section(ws1, cur, "MONTH THEME & PRIORITY", 4)
    if theme_clean: cur = _kv(ws1, cur, "Theme", theme_clean, 4)
    if priority:    cur = _kv(ws1, cur, "Month Priority", priority, 4)
    cur += 1

    mix_raw = _get(md_text, r'CONTENT MIX BREAKDOWN')
    mix_tbls = _tables(mix_raw)
    if mix_tbls:
        cur = _section(ws1, cur, "CONTENT MIX BREAKDOWN", 4)
        h, r = mix_tbls[0]
        cur = _table(ws1, cur, h, r); cur += 1

    _widths(ws1, {"A": 16, "B": 16, "C": 30, "D": 45})
    plat_raw = _get(md_text, r'PLATFORM ALLOCATION')
    plat_tbls = _tables(plat_raw)
    if plat_tbls:
        cur = _section(ws1, cur, "PLATFORM ALLOCATION", 4)
        h, r = plat_tbls[0]
        _table(ws1, cur, h, r)

    # ── Sheet 2: Weekly Breakdown ─────────────────────────────────────────────
    ws2 = wb.create_sheet("Weekly Breakdown"); _init(ws2)
    _widths(ws2, {"A": 10, "B": 14, "C": 14, "D": 16, "E": 42, "F": 25})
    cur2 = _title(ws2, f"WEEKLY CONTENT BREAKDOWN — {month_label}", 6)

    weekly_section = _get(md_text, r'WEEKLY BREAKDOWN')
    week_blocks = re.split(r'(?=### Week \d+)', weekly_section)
    for block in week_blocks[1:]:
        wk_label_m = re.match(r'### (Week \d+[^\n]+)', block)
        wk_label   = wk_label_m.group(1).strip() if wk_label_m else "Week"
        wk_num_m   = re.search(r'Week (\d+)', wk_label)
        wk_num     = int(wk_num_m.group(1)) if wk_num_m else 1
        goal_m     = re.search(r'\*\*Goal:\*\*\s*(.+)', block)
        goal       = goal_m.group(1).strip() if goal_m else ""
        tbls       = _tables(block)
        fill_hex   = _WEEK_FILLS[min(wk_num - 1, 3)]

        cur2 = _section(ws2, cur2, wk_label, 6, fill_hex)
        if goal:
            cell = ws2.cell(row=cur2, column=1, value=f"Goal: {goal}")
            cell.font = Font(italic=True, size=10)
            ws2.merge_cells(start_row=cur2, start_column=1, end_row=cur2, end_column=6)
            ws2.row_dimensions[cur2].height = 16
            cur2 += 1

        if tbls:
            heads, rows = tbls[0]
            while len(heads) < 6: heads.append("")
            _hrow(ws2, cur2, heads[:6], fill_hex)
            cur2 += 1
            for row in rows:
                pillar  = row[3].lower() if len(row) > 3 else ""
                pfill   = _PILLAR_FILL.get(pillar, _WHITE)
                for c, val in enumerate(row[:6], 1):
                    cell = ws2.cell(row=cur2, column=c, value=val)
                    cell.fill = _f(pfill)
                    cell.alignment = Alignment(wrap_text=True, vertical="center")
                    cell.border = _thin()
                    if c == 4: cell.font = Font(bold=True)
                ws2.row_dimensions[cur2].height = 24
                cur2 += 1
        cur2 += 1

    # ── Sheet 3: AI Videos & Promo ────────────────────────────────────────────
    ws3 = wb.create_sheet("AI Videos & Promo"); _init(ws3)
    _widths(ws3, {"A": 10, "B": 8, "C": 14, "D": 50, "E": 40})
    cur3 = _title(ws3, "AI AVATAR VIDEOS + PROMOTIONAL STRATEGY", 5)

    ai_raw  = _get(md_text, r'AI AVATAR VIDEO PLAN')
    ai_tbls = _tables(ai_raw)
    cur3 = _section(ws3, cur3, "AI AVATAR VIDEO PLAN — 3 videos/month via HeyGen", 5, _PURPLE)
    if ai_tbls:
        h, r = ai_tbls[0]; cur3 = _table(ws3, cur3, h, r, hfill=_PURPLE); cur3 += 1

    promo_raw = _get(md_text, r'PROMOTIONAL STRATEGY')
    offer_m   = re.search(r'\*\*Offer angle[^:]*:\*\*\s*(.+)', promo_raw)
    offer     = offer_m.group(1).strip() if offer_m else ""
    cur3 = _section(ws3, cur3, "PROMOTIONAL STRATEGY", 5, _DARK_RED)
    if offer: cur3 = _kv(ws3, cur3, "Offer / CTA", offer, 5)
    in_sched = False
    for line in promo_raw.splitlines():
        stripped = line.strip()
        if 'Promotional post schedule' in stripped: in_sched = True; continue
        if in_sched and (stripped.startswith('*') or stripped.startswith('-')):
            cell = ws3.cell(row=cur3, column=1, value=f"• {stripped.lstrip('*-').strip()}")
            cell.alignment = Alignment(wrap_text=True)
            ws3.merge_cells(start_row=cur3, start_column=1, end_row=cur3, end_column=5)
            ws3.row_dimensions[cur3].height = 22; cur3 += 1
        elif in_sched and stripped and not stripped.startswith('*'): break

    # ── Sheet 4: Metrics & Hashtags ───────────────────────────────────────────
    ws4 = wb.create_sheet("Metrics & Hashtags"); _init(ws4)
    _widths(ws4, {"A": 28, "B": 18, "C": 52})
    cur4 = _title(ws4, f"SUCCESS METRICS + HASHTAG STRATEGY — {month_label}", 3)

    metrics_raw  = _get(md_text, r'SUCCESS METRICS')
    metrics_tbls = _tables(metrics_raw)
    cur4 = _section(ws4, cur4, "KPI TARGETS FOR THE MONTH", 3)
    if metrics_tbls:
        h, r = metrics_tbls[0]; cur4 = _table(ws4, cur4, h, r); cur4 += 1

    hashtag_raw = _get(md_text, r'HASHTAG STRATEGY')
    cur4 = _section(ws4, cur4, "HASHTAG STRATEGY", 3)
    for line in hashtag_raw.splitlines():
        line = line.strip()
        if not line: continue
        if ':' in line:
            parts = line.lstrip('-').strip().split(':', 1)
            ws4.cell(row=cur4, column=1, value=parts[0].strip()).font = Font(bold=True)
            c = ws4.cell(row=cur4, column=2, value=parts[1].strip())
            ws4.merge_cells(start_row=cur4, start_column=2, end_row=cur4, end_column=3)
            ws4.row_dimensions[cur4].height = 20; cur4 += 1
    cur4 += 1

    mentor_raw = _get(md_text, r'MENTOR NOTE')
    if not mentor_raw:
        mm = re.search(r'## Month \d+ MENTOR NOTE\n(.*?)(?=## |\Z)', md_text, re.DOTALL)
        mentor_raw = mm.group(1).strip() if mm else ""
    if mentor_raw:
        cur4 = _section(ws4, cur4, "MENTOR NOTE", 3)
        _text(ws4, cur4, _clean(mentor_raw), 3, italic=True, height=80)

    out_dir = Path(f"output/{brand_slug}"); out_dir.mkdir(parents=True, exist_ok=True)
    safe = (month_str or month_label).replace(" ", "_").replace("/", "-")
    xlsx_path = out_dir / f"MONTHLY_PLAN_{safe}.xlsx"
    wb.save(str(xlsx_path))
    return str(xlsx_path)


# ═════════════════════════════════════════════════════════════════════════════
# 2. WEEKLY CALENDAR (from JSON)
# ═════════════════════════════════════════════════════════════════════════════

def weekly_calendar_to_excel(brand_slug: str, calendar: dict) -> str:
    wb = openpyxl.Workbook()

    week_label   = calendar.get("week", "Weekly Calendar")
    week_start   = calendar.get("week_start", "")
    week_goal    = calendar.get("week_goal", "")
    notes        = calendar.get("notes", "")
    posts        = calendar.get("posts", [])
    content_mix  = calendar.get("content_mix", {})

    # ── Sheet 1: Post Schedule ────────────────────────────────────────────────
    ws1 = wb.active; ws1.title = "Post Schedule"; _init(ws1)
    _widths(ws1, {"A": 30, "B": 14, "C": 12, "D": 15, "E": 38, "F": 36, "G": 20, "H": 12})
    cur = _title(ws1, f"WEEKLY CONTENT CALENDAR — {week_label}", 8)
    if week_goal: cur = _kv(ws1, cur, "Week Goal", week_goal, 8)
    if notes:     cur = _kv(ws1, cur, "Creative Notes", notes, 8)
    cur += 1

    headers = ["Post ID", "Platform", "Type", "Pillar", "Topic", "Hook", "Scheduled (EST)", "Status"]
    cur = _hrow(ws1, cur, headers, _DARK_BLUE)

    for post in posts:
        pillar  = post.get("content_pillar", "")
        manual  = post.get("manual_only", False)
        pfill   = _PILLAR_FILL.get(pillar.lower(), _WHITE)
        vals = [
            post.get("post_id", ""),
            post.get("platform", "").upper(),
            post.get("type", ""),
            pillar.title(),
            post.get("topic", ""),
            post.get("hook", ""),
            post.get("scheduled_est", ""),
            "MANUAL" if manual else post.get("status", "planned").title(),
        ]
        for c, val in enumerate(vals, 1):
            cell = ws1.cell(row=cur, column=c, value=val)
            cell.fill = _f(pfill)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.border = _thin()
            if c == 4: cell.font = Font(bold=True)
            if c == 8 and manual: cell.font = Font(bold=True, color=_DARK_RED)
        ws1.row_dimensions[cur].height = 30
        cur += 1

    # ── Sheet 2: Post Briefs ──────────────────────────────────────────────────
    ws2 = wb.create_sheet("Post Briefs"); _init(ws2)
    _widths(ws2, {"A": 22, "B": 65})
    cur2 = _title(ws2, f"POST BRIEFS — {week_label}", 2)

    for post in posts:
        pillar    = post.get("content_pillar", "")
        pfill_hex = _PILLAR_FILL.get(pillar.lower(), "CCCCCC")
        header    = f"  {post.get('post_id','')}  |  {post.get('platform','').upper()}  |  {post.get('type','').upper()}"
        cell = ws2.cell(row=cur2, column=1, value=header)
        cell.font = Font(bold=True, color=_WHITE)
        cell.fill = _f(pfill_hex)
        cell.alignment = Alignment(horizontal="left", vertical="center")
        ws2.merge_cells(start_row=cur2, start_column=1, end_row=cur2, end_column=2)
        ws2.row_dimensions[cur2].height = 20; cur2 += 1

        for key, val in [
            ("Topic",          post.get("topic", "")),
            ("Hook",           post.get("hook", "")),
            ("Key Points",     " | ".join(post.get("key_points", []))),
            ("CTA",            post.get("cta", "")),
            ("Scheduled",      post.get("scheduled_est", "")),
            ("Needs HeyGen",   "Yes" if post.get("needs_heygen") else ""),
            ("Needs ElevenLabs","Yes" if post.get("needs_elevenlabs") else ""),
            ("Manual Only",    "YES — post manually" if post.get("manual_only") else ""),
        ]:
            if val: cur2 = _kv(ws2, cur2, key, val, 2)
        cur2 += 1

    # ── Sheet 3: Summary ─────────────────────────────────────────────────────
    ws3 = wb.create_sheet("Summary"); _init(ws3)
    _widths(ws3, {"A": 22, "B": 12, "C": 20})
    cur3 = _title(ws3, f"WEEK SUMMARY — {week_label}", 3)

    cur3 = _section(ws3, cur3, "CONTENT MIX", 3)
    cur3 = _hrow(ws3, cur3, ["Pillar", "Posts", "% of Week"])
    total = sum(content_mix.values()) or 1
    for pillar, count in content_mix.items():
        pfill = _PILLAR_FILL.get(pillar.lower(), _WHITE)
        for c, val in enumerate([pillar.title(), count, f"{round(count/total*100)}%"], 1):
            cell = ws3.cell(row=cur3, column=c, value=val)
            cell.fill = _f(pfill)
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = _thin()
            if c == 1: cell.font = Font(bold=True)
        ws3.row_dimensions[cur3].height = 22; cur3 += 1
    cur3 += 1

    plat_counts: dict = {}
    for post in posts:
        p = post.get("platform", "?")
        plat_counts[p] = plat_counts.get(p, 0) + 1

    cur3 = _section(ws3, cur3, "PLATFORM BREAKDOWN", 3)
    cur3 = _hrow(ws3, cur3, ["Platform", "Posts", "Auto-Scheduled"])
    for plat, count in plat_counts.items():
        auto = sum(1 for p in posts if p.get("platform") == plat and not p.get("manual_only"))
        cur3 = _drow(ws3, cur3, [plat.replace("_", " ").title(), count, f"{auto}/{count}"],
                     alt=(cur3 % 2 == 0))

    out_dir = Path(f"output/{brand_slug}/calendar"); out_dir.mkdir(parents=True, exist_ok=True)
    try:
        dt = datetime.strptime(week_start, "%Y-%m-%d")
        xlsx_name = f"week_{dt.strftime('%Y')}-{dt.strftime('%U')}.xlsx"
    except Exception:
        xlsx_name = f"week_{week_start or 'calendar'}.xlsx"
    xlsx_path = out_dir / xlsx_name
    wb.save(str(xlsx_path))
    return str(xlsx_path)


# ═════════════════════════════════════════════════════════════════════════════
# 3. WEEKLY ANALYTICS REPORT
# ═════════════════════════════════════════════════════════════════════════════

def weekly_report_to_excel(brand_slug: str, md_text: str, week_str: str = "") -> str:
    wb = openpyxl.Workbook()

    brand_name = brand_slug.replace("-", " ").title()
    m = re.search(r'## Brand:\s*(.+)', md_text)
    if m: brand_name = m.group(1).strip()
    week_label = week_str
    m = re.search(r'## Week:\s*(.+)', md_text)
    if m: week_label = m.group(1).strip()

    # ── Sheet 1: Summary ─────────────────────────────────────────────────────
    ws1 = wb.active; ws1.title = "Summary"; _init(ws1)
    _widths(ws1, {"A": 22, "B": 65})
    cur = _title(ws1, f"WEEKLY PERFORMANCE REPORT — {week_label}  |  {brand_name.upper()}", 2)

    exec_raw  = _get(md_text, r'EXECUTIVE SUMMARY')
    rating_m  = re.search(r'\*\*Week Rating:\*\*\s*(.+)', exec_raw)
    rating    = rating_m.group(1).strip() if rating_m else ""
    exec_text = _clean(re.sub(r'\*\*Week Rating:\*\*.+', '', exec_raw).strip())

    cur = _section(ws1, cur, "EXECUTIVE SUMMARY", 2)
    if exec_text: cur = _text(ws1, cur, exec_text, 2, height=60)
    if rating:    cur = _kv(ws1, cur, "Week Rating", rating, 2)
    cur += 1

    top_raw    = _get(md_text, r'TOP 3 POSTS THIS WEEK')
    cur = _section(ws1, cur, "TOP 3 POSTS THIS WEEK", 2, _DARK_GREEN)
    for i, block in enumerate(re.split(r'### #\d+', top_raw)[1:], 1):
        lines = block.strip().splitlines()
        title = _clean(lines[0].strip()) if lines else f"Post #{i}"
        ws1.cell(row=cur, column=1, value=f"#{i} {title}").font = Font(bold=True)
        ws1.row_dimensions[cur].height = 18; cur += 1
        body = _clean('\n'.join(lines[1:]).strip())
        if body: cur = _text(ws1, cur, body, 2, height=max(40, len(body)//4))
    cur += 1

    under_raw = _get(md_text, r'UNDERPERFORMERS')
    if under_raw:
        cur = _section(ws1, cur, "UNDERPERFORMERS", 2, _DARK_RED)
        cur = _text(ws1, cur, _clean(under_raw), 2, height=60); cur += 1

    next_raw = _get(md_text, r'NEXT WEEK PRIORITIES')
    if next_raw:
        cur = _section(ws1, cur, "NEXT WEEK PRIORITIES", 2, _MED_BLUE)
        _text(ws1, cur, _clean(next_raw), 2, height=60)

    # ── Sheet 2: Platform Metrics ─────────────────────────────────────────────
    ws2 = wb.create_sheet("Platform Metrics"); _init(ws2)
    _widths(ws2, {"A": 14, "B": 8, "C": 20, "D": 20, "E": 25, "F": 16, "G": 14})
    cur2 = _title(ws2, f"PLATFORM & CONTENT METRICS — {week_label}", 7)

    metrics_raw  = _get(md_text, r'PERFORMANCE METRICS')
    all_tbls     = _tables(metrics_raw)
    if all_tbls:
        cur2 = _section(ws2, cur2, "PLATFORM BREAKDOWN", 7)
        h, r = all_tbls[0]; cur2 = _table(ws2, cur2, h, r); cur2 += 1
    if len(all_tbls) >= 2:
        cur2 = _section(ws2, cur2, "CONTENT PILLAR PERFORMANCE", 7)
        h, r = all_tbls[1]; _table(ws2, cur2, h, r)

    # ── Sheet 3: Conversion & Analysis ────────────────────────────────────────
    ws3 = wb.create_sheet("Conversion & Analysis"); _init(ws3)
    _widths(ws3, {"A": 24, "B": 16, "C": 16, "D": 14})
    cur3 = _title(ws3, f"CONVERSION METRICS + ANALYSIS — {week_label}", 4)

    conv_raw  = _get(md_text, r'CONVERSION METRICS')
    conv_tbls = _tables(conv_raw)
    cur3 = _section(ws3, cur3, "CONVERSION METRICS", 4)
    if conv_tbls:
        h, r = conv_tbls[0]; cur3 = _table(ws3, cur3, h, r); cur3 += 1

    trend_raw = _get(md_text, r'TREND ANALYSIS')
    if trend_raw:
        cur3 = _section(ws3, cur3, "TREND ANALYSIS", 4)
        cur3 = _text(ws3, cur3, _clean(trend_raw), 4, height=80); cur3 += 1

    notes_raw = _get(md_text, r'PLATFORM-SPECIFIC NOTES')
    if notes_raw:
        cur3 = _section(ws3, cur3, "PLATFORM-SPECIFIC NOTES", 4)
        cur3 = _text(ws3, cur3, _clean(notes_raw), 4, height=80); cur3 += 1

    viral_raw = _get(md_text, r'VIRAL CANDIDATES')
    if viral_raw and 'No viral' not in viral_raw:
        cur3 = _section(ws3, cur3, "VIRAL CANDIDATES", 4, _ORANGE)
        _text(ws3, cur3, _clean(viral_raw), 4, height=40)

    out_dir = Path(f"output/{brand_slug}/analytics"); out_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[^\w\-]', '_', week_str or week_label)
    xlsx_path = out_dir / f"WEEKLY_REPORT_{safe}.xlsx"
    wb.save(str(xlsx_path))
    return str(xlsx_path)


# ═════════════════════════════════════════════════════════════════════════════
# 4. WEEKLY MENTOR LESSON
# ═════════════════════════════════════════════════════════════════════════════

def weekly_lesson_to_excel(brand_slug: str, md_text: str, date_str: str = "") -> str:
    wb = openpyxl.Workbook()

    brand_name = brand_slug.replace("-", " ").title()
    m = re.search(r'# Weekly Marketing Lesson\s*[—–-]\s*(.+)', md_text)
    if m: brand_name = m.group(1).strip()
    week_date = date_str or datetime.now().strftime("%Y-%m-%d")
    m = re.search(r'## Week of\s*(.+)', md_text)
    if m: week_date = m.group(1).strip()

    ws = wb.active; ws.title = "Weekly Lesson"; _init(ws)
    _widths(ws, {"A": 26, "B": 70})
    cur = _title(ws, f"WEEKLY MARKETING LESSON — {brand_name.upper()}", 2)
    ws.cell(row=cur, column=1, value=f"Week of {week_date}").font = Font(italic=True)
    ws.row_dimensions[cur].height = 18; cur += 2

    SECTIONS = [
        (r"What Happened This Week",              "WHAT HAPPENED THIS WEEK (Plain English)", _MED_BLUE),
        (r"The Winning Pattern",                   "THE WINNING PATTERN",                     _DARK_GREEN),
        (r"The Learning From What Didn.t Work",    "WHAT DIDN'T WORK — THE LEARNING",         _DARK_RED),
        (r"One Framework to Know This Week",       "ONE FRAMEWORK TO KNOW THIS WEEK",         _PURPLE),
        (r"Next Week.*Watch",                      "NEXT WEEK: WHAT TO WATCH FOR",            _ORANGE),
    ]
    for pattern, label, fill_hex in SECTIONS:
        content = _get(md_text, pattern)
        if not content: continue
        cur = _section(ws, cur, label, 2, fill_hex)
        cur = _text(ws, cur, _clean(content), 2, height=max(60, min(200, len(content)//3)))
        cur += 1

    out_dir = Path(f"output/{brand_slug}/mentor"); out_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = out_dir / f"weekly_lesson_{date_str or datetime.now().strftime('%Y-%m-%d')}.xlsx"
    wb.save(str(xlsx_path))
    return str(xlsx_path)


# ═════════════════════════════════════════════════════════════════════════════
# 5. DECISION LOG
# ═════════════════════════════════════════════════════════════════════════════

def decision_log_to_excel(brand_slug: str) -> str:
    log_path = Path(f"output/{brand_slug}/mentor/decision_log.md")
    if not log_path.exists():
        return ""
    md_text = log_path.read_text()

    rows = []
    for block in re.split(r'(?=### \[)', md_text):
        m = re.match(r'### \[([^\]]+)\]\s+(.+?)\s*→\s*(.+)', block.strip())
        if not m: continue
        date_s, agent, action = m.group(1), m.group(2).strip(), m.group(3).strip()

        def _field(pattern):
            fm = re.search(rf'\*\*{pattern}[^:]*:\*\*\s*(.+?)(?=\n\n|\n\*\*|\Z)', block, re.DOTALL)
            return _clean(fm.group(1).strip()) if fm else ""

        rows.append([
            date_s, agent, action,
            _field("Why"),
            _field("Marketing principle"),
            _field("The alternative"),
            _field("What to watch"),
        ])

    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Decision Log"; _init(ws)
    _widths(ws, {"A": 20, "B": 18, "C": 35, "D": 40, "E": 40, "F": 35, "G": 30})
    _title(ws, f"DECISION LOG — {brand_slug.upper()}", 7)
    _hrow(ws, 2, ["Date (UTC)", "Agent", "Action", "Why", "Marketing Principle",
                  "Alternative Considered", "What to Watch"], _DARK_BLUE)

    for i, row in enumerate(rows, 3):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=i, column=c, value=val)
            cell.fill = _f(_GRAY if i % 2 == 0 else _WHITE)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = _thin()
            if c in (1, 2): cell.font = Font(bold=True)
        ws.row_dimensions[i].height = max(40, min(120, len(str(row[3]))//4 + 20))

    out_dir = Path(f"output/{brand_slug}/mentor"); out_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = out_dir / "decision_log.xlsx"
    wb.save(str(xlsx_path))
    return str(xlsx_path)
