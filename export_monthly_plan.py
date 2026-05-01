"""Export Velora Monthly Plan to Excel."""
import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side
)
from openpyxl.utils import get_column_letter

wb = openpyxl.Workbook()

# ── helpers ────────────────────────────────────────────────────────────────

def thin_border():
    s = Side(style="thin")
    return Border(left=s, right=s, top=s, bottom=s)

def set_col_widths(ws, widths: dict):
    for col_letter, w in widths.items():
        ws.column_dimensions[col_letter].width = w

def header_row(ws, row, values, fill_hex, font_color="FFFFFF", bold=True):
    fill = PatternFill("solid", fgColor=fill_hex)
    font = Font(bold=bold, color=font_color)
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border()

def data_row(ws, row, values, alt=False, bold_first=False):
    fill = PatternFill("solid", fgColor="F5F5F5" if alt else "FFFFFF")
    for col, val in enumerate(values, 1):
        cell = ws.cell(row=row, column=col, value=val)
        cell.fill = fill
        cell.font = Font(bold=(bold_first and col == 1))
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = thin_border()

def section_title(ws, row, text, span, fill_hex="1E3A5F"):
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = Font(bold=True, color="FFFFFF", size=12)
    cell.fill = PatternFill("solid", fgColor=fill_hex)
    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    ws.row_dimensions[row].height = 22

# ══════════════════════════════════════════════════════════════════════════
# SHEET 1 — Overview
# ══════════════════════════════════════════════════════════════════════════
ws1 = wb.active
ws1.title = "Overview"
ws1.sheet_view.showGridLines = False
ws1.row_dimensions[1].height = 40

# Title banner
title_cell = ws1.cell(row=1, column=1,
    value="MONTHLY CONTENT PLAN — April 2026  |  VELORA")
title_cell.font = Font(bold=True, size=16, color="FFFFFF")
title_cell.fill = PatternFill("solid", fgColor="1E3A5F")
title_cell.alignment = Alignment(horizontal="center", vertical="center")
ws1.merge_cells("A1:D1")

# Meta
meta = [
    ("Brand", "Velora"),
    ("Month", "April 2026"),
    ("Brand Journey", "Month 1"),
    ("Generated", "2026-04-26"),
    ("Month 1 Priority",
     "Build awareness and make the first sales of the "
     "Freelancer Invoice and Payment Tracker"),
]
for i, (k, v) in enumerate(meta, 3):
    ws1.cell(row=i, column=1, value=k).font = Font(bold=True)
    ws1.cell(row=i, column=2, value=v)
    ws1.row_dimensions[i].height = 18

# Theme block
ws1.cell(row=9, column=1, value="Month Theme").font = Font(bold=True)
ws1.merge_cells("B9:D9")
theme_cell = ws1.cell(row=9, column=2,
    value='"Financial Foundations" — Build awareness and establish '
    'credibility in financial management & accounting for freelancers '
    'and small business owners.')
theme_cell.alignment = Alignment(wrap_text=True)
ws1.row_dimensions[9].height = 48

set_col_widths(ws1, {"A": 22, "B": 55, "C": 20, "D": 20})

# ── Content Mix ─────────────────────────────────────────────────────────
section_title(ws1, 12, "CONTENT MIX BREAKDOWN (20 posts)", 4)
header_row(ws1, 13,
           ["Content Pillar", "Posts", "%", "Purpose This Month"],
           "2E6DA4")
content_mix = [
    ("Educational", 8, "40%",
     "Establish authority and build trust with financial management tips."),
    ("Entertaining", 5, "25%",
     "Humanize the brand with relatable stories and brand personality."),
    ("Inspirational", 4, "20%",
     "Motivate audience to take control of their finances."),
    ("Promotional", 3, "15%",
     "Introduce the Freelancer Invoice & Payment Tracker and drive sales."),
    ("TOTAL", 20, "100%", ""),
]
for i, row in enumerate(content_mix, 14):
    data_row(ws1, i, row, alt=(i % 2 == 0),
             bold_first=(row[0] == "TOTAL"))

# ── Platform Allocation ──────────────────────────────────────────────────
section_title(ws1, 20, "PLATFORM ALLOCATION", 4)
header_row(ws1, 21,
           ["Platform", "Posts This Month", "Post Types", "Why"],
           "2E6DA4")
platforms = [
    ("Instagram", 6, "Educational (3), Entertaining (2), Promotional (1)",
     "Visual content and stories build brand awareness and engagement."),
    ("YouTube", 2, "Educational (1), Inspirational (1)",
     "In-depth video content establishes authority."),
    ("Pinterest", 4, "Educational (2), Entertaining (1), Inspirational (1)",
     "Visual boards & infographics drive traffic to the website."),
    ("Twitter / X", 4, "Educational (2), Entertaining (1), Promotional (1)",
     "Real-time engagement builds brand awareness and drives sales."),
    ("Reddit", 1, "Educational",
     "Participate in subreddits to build credibility (manual posting)."),
]
for i, row in enumerate(platforms, 22):
    data_row(ws1, i, row, alt=(i % 2 == 0))

ws1.row_dimensions[22].height = 30
for r in range(22, 28):
    ws1.row_dimensions[r].height = 30

# ══════════════════════════════════════════════════════════════════════════
# SHEET 2 — Weekly Plan
# ══════════════════════════════════════════════════════════════════════════
ws2 = wb.create_sheet("Weekly Plan")
ws2.sheet_view.showGridLines = False

title2 = ws2.cell(row=1, column=1, value="WEEKLY CONTENT BREAKDOWN — April 2026")
title2.font = Font(bold=True, size=14, color="FFFFFF")
title2.fill = PatternFill("solid", fgColor="1E3A5F")
title2.alignment = Alignment(horizontal="center", vertical="center")
ws2.merge_cells("A1:F1")
ws2.row_dimensions[1].height = 36

set_col_widths(ws2, {"A": 10, "B": 14, "C": 14, "D": 16, "E": 42, "F": 32})

weeks = [
    {
        "label": "Week 1 (Days 1–7) — Introduction to Financial Management",
        "goal": "Establish the brand as a credible source of financial management information.",
        "color": "4472C4",
        "posts": [
            ("Mon", "Instagram", "Post", "Educational",
             "Introduction to financial management for freelancers", ""),
            ("Tue", "Twitter / X", "Tweet", "Educational",
             "Top 5 financial mistakes freelancers make", ""),
            ("Wed", "YouTube", "Video", "Educational",
             "Financial planning for small business owners", "HeyGen video"),
            ("Thu", "Pinterest", "Infographic", "Educational",
             "Financial management tips for freelancers", ""),
            ("Fri", "Facebook", "Post", "Entertaining",
             "Story of a successful freelancer who managed their finances well",
             "MANUAL — not auto-scheduled"),
            ("Sat", "Instagram", "Story", "Entertaining",
             "Q&A session on financial management", ""),
            ("Sun", "Reddit", "Comment", "Educational",
             "Participate in a relevant subreddit discussion",
             "MANUAL — post it yourself"),
        ],
    },
    {
        "label": "Week 2 (Days 8–14) — Financial Tools and Resources",
        "goal": "Introduce the Freelancer Invoice and Payment Tracker and provide valuable resources.",
        "color": "2E75B6",
        "posts": [
            ("Mon", "Twitter / X", "Tweet", "Promotional",
             "Introducing the Freelancer Invoice and Payment Tracker", ""),
            ("Tue", "Instagram", "Post", "Educational",
             "Review of popular financial management tools", ""),
            ("Wed", "YouTube", "Video", "Inspirational",
             "Success story of a small business owner who used the Tracker",
             "HeyGen video"),
            ("Thu", "Pinterest", "Board", "Educational",
             "Collection of financial management resources", ""),
            ("Fri", "Facebook", "Post", "Entertaining",
             "Behind-the-scenes look at the development of the Tracker",
             "MANUAL — not auto-scheduled"),
            ("Sat", "Instagram", "Story", "Entertaining",
             "Sneak peek of an upcoming feature", ""),
            ("Sun", "Reddit", "Post", "Educational",
             "Share a valuable resource on financial management",
             "MANUAL — post it yourself"),
        ],
    },
    {
        "label": "Week 3 (Days 15–21) — Financial Growth and Optimization",
        "goal": "Provide valuable insights on financial growth and optimization.",
        "color": "1F618D",
        "posts": [
            ("Mon", "Instagram", "Post", "Educational",
             "Tips on optimizing financial performance", ""),
            ("Tue", "Twitter / X", "Tweet", "Educational",
             "Importance of financial planning for business growth", ""),
            ("Wed", "YouTube", "Video", "Inspirational",
             "Interview with a successful entrepreneur on financial growth",
             "HeyGen video"),
            ("Thu", "Pinterest", "Infographic", "Educational",
             "Financial optimization strategies for small business owners", ""),
            ("Fri", "Facebook", "Post", "Entertaining",
             "Story of a business that achieved financial success",
             "MANUAL — not auto-scheduled"),
            ("Sat", "Instagram", "Story", "Entertaining",
             "Q&A session on financial growth", ""),
            ("Sun", "Reddit", "Comment", "Educational",
             "Participate in a relevant subreddit discussion",
             "MANUAL — post it yourself"),
        ],
    },
    {
        "label": "Week 4 (Days 22–28+) — Financial Stability and Security",
        "goal": "Emphasize the importance of financial stability and security.",
        "color": "154360",
        "posts": [
            ("Mon", "Twitter / X", "Tweet", "Educational",
             "Importance of financial stability for freelancers", ""),
            ("Tue", "Instagram", "Post", "Educational",
             "Tips on achieving financial security", ""),
            ("Wed", "YouTube", "Video", "Inspirational",
             "Success story of a freelancer who achieved financial stability", ""),
            ("Thu", "Pinterest", "Board", "Educational",
             "Collection of financial stability resources", ""),
            ("Fri", "Facebook", "Post", "Promotional",
             "Special offer on the Freelancer Invoice and Payment Tracker",
             "MANUAL — not auto-scheduled"),
            ("Sat", "Instagram", "Story", "Entertaining",
             "Behind-the-scenes look at the brand", ""),
            ("Sun", "Reddit", "Post", "Educational",
             "Share a valuable resource on financial stability",
             "MANUAL — post it yourself"),
        ],
    },
]

PILLAR_COLORS = {
    "Educational": "D6E4F0",
    "Entertaining": "D5F5E3",
    "Inspirational": "FDF2D0",
    "Promotional": "FADBD8",
}

cur_row = 3
for week in weeks:
    # Week section header
    section_title(ws2, cur_row, week["label"], 6, week["color"])
    cur_row += 1

    # Goal sub-row
    goal_cell = ws2.cell(row=cur_row, column=1, value=f"Goal: {week['goal']}")
    goal_cell.font = Font(italic=True, size=10)
    ws2.merge_cells(
        start_row=cur_row, start_column=1,
        end_row=cur_row, end_column=6
    )
    cur_row += 1

    # Column headers
    header_row(ws2, cur_row,
               ["Day", "Platform", "Type", "Pillar", "Topic / Hook", "Notes"],
               week["color"])
    cur_row += 1

    for post in week["posts"]:
        pillar = post[3]
        fill_hex = PILLAR_COLORS.get(pillar, "FFFFFF")
        fill = PatternFill("solid", fgColor=fill_hex)
        for col, val in enumerate(post, 1):
            cell = ws2.cell(row=cur_row, column=col, value=val)
            cell.fill = fill
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.border = thin_border()
            if col == 4:  # pillar bold
                cell.font = Font(bold=True)
        ws2.row_dimensions[cur_row].height = 28
        cur_row += 1

    cur_row += 1  # blank row between weeks

# ══════════════════════════════════════════════════════════════════════════
# SHEET 3 — AI Videos & Promo
# ══════════════════════════════════════════════════════════════════════════
ws3 = wb.create_sheet("AI Videos & Promo")
ws3.sheet_view.showGridLines = False

t3 = ws3.cell(row=1, column=1, value="AI AVATAR VIDEOS + PROMOTIONAL STRATEGY")
t3.font = Font(bold=True, size=14, color="FFFFFF")
t3.fill = PatternFill("solid", fgColor="1E3A5F")
t3.alignment = Alignment(horizontal="center", vertical="center")
ws3.merge_cells("A1:E1")
ws3.row_dimensions[1].height = 36

set_col_widths(ws3, {"A": 10, "B": 8, "C": 14, "D": 50, "E": 40})

# AI videos table
section_title(ws3, 3, "AI AVATAR VIDEO PLAN — 3 videos via HeyGen (free tier)", 5)
header_row(ws3, 4,
           ["Video #", "Week", "Platform", "Topic", "Why This Topic"],
           "7B68EE")
videos = [
    (1, 1, "YouTube",
     "Introduction to financial management for freelancers",
     "Establish authority and build trust"),
    (2, 2, "YouTube",
     "Success story of a small business owner who used the Freelancer "
     "Invoice and Payment Tracker",
     "Showcase the product's benefits and build credibility"),
    (3, 3, "YouTube",
     "Tips on optimizing financial performance",
     "Provide valuable insights and establish brand as thought leader"),
]
for i, row in enumerate(videos, 5):
    data_row(ws3, i, row, alt=(i % 2 == 0))
    ws3.row_dimensions[i].height = 30

# Promo strategy
section_title(ws3, 9, "PROMOTIONAL STRATEGY (3 posts — Awareness → Consideration → Conversion)", 5)

intro_cell = ws3.cell(row=10, column=1,
    value="Offer: 10% off the Freelancer Invoice & Payment Tracker for the first 100 customers  |  Code: PENNY10")
intro_cell.font = Font(bold=True, italic=True)
ws3.merge_cells("A10:E10")
ws3.row_dimensions[10].height = 20

header_row(ws3, 11,
           ["Week", "Platform", "Stage", "Topic", "Notes"],
           "C0392B")
promo = [
    (2, "Twitter / X", "Awareness",
     "Introducing the Freelancer Invoice and Payment Tracker",
     "Auto-scheduled via Zernio"),
    (3, "Facebook", "Consideration",
     "Success story of a small business owner",
     "MANUAL — Facebook not in Zernio"),
    (4, "Instagram", "Conversion",
     "Special offer — 10% off (code PENNY10)",
     "Auto-scheduled via Zernio"),
]
for i, row in enumerate(promo, 12):
    data_row(ws3, i, row, alt=(i % 2 == 0))
    ws3.row_dimensions[i].height = 24

# ══════════════════════════════════════════════════════════════════════════
# SHEET 4 — Success Metrics
# ══════════════════════════════════════════════════════════════════════════
ws4 = wb.create_sheet("Success Metrics")
ws4.sheet_view.showGridLines = False

t4 = ws4.cell(row=1, column=1, value="SUCCESS METRICS — April 2026")
t4.font = Font(bold=True, size=14, color="FFFFFF")
t4.fill = PatternFill("solid", fgColor="1E3A5F")
t4.alignment = Alignment(horizontal="center", vertical="center")
ws4.merge_cells("A1:C1")
ws4.row_dimensions[1].height = 36

set_col_widths(ws4, {"A": 28, "B": 18, "C": 52})

section_title(ws4, 3, "KPI TARGETS FOR MONTH 1", 3)
header_row(ws4, 4, ["Metric", "Target", "Why This Target"], "2E75B6")
metrics = [
    ("Total Impressions", "10,000",
     "Build brand awareness and reach a wider audience"),
    ("Avg Engagement Rate", "2%",
     "Drive engagement and build a loyal community"),
    ("Profile Visits", "500",
     "Increase website traffic and drive sales"),
    ("Product Link Clicks", "100",
     "Encourage sales and conversions"),
    ("Sales / Revenue", "$1,000",
     "Achieve the first sales and generate revenue"),
    ("New Followers", "1,000",
     "Build a loyal community and increase brand awareness"),
]
for i, row in enumerate(metrics, 5):
    data_row(ws4, i, row, alt=(i % 2 == 0))
    ws4.row_dimensions[i].height = 24

# Hashtag strategy
section_title(ws4, 12, "HASHTAG STRATEGY", 3)
hashtags = [
    ("Primary", "#financialmanagement  #freelance  #smallbusiness", ""),
    ("Secondary", "#accounting  #entrepreneurship  #productivity", ""),
    ("Trending (test)", "#financialfreedom  #smallbusinessowner  #freelancelife", ""),
]
for i, (cat, tags, _) in enumerate(hashtags, 13):
    ws4.cell(row=i, column=1, value=cat).font = Font(bold=True)
    ws4.cell(row=i, column=2, value=tags)
    ws4.merge_cells(
        start_row=i, start_column=2, end_row=i, end_column=3
    )
    ws4.row_dimensions[i].height = 20

# Mentor note
section_title(ws4, 17, "MENTOR NOTE", 3)
note_cell = ws4.cell(row=18, column=1,
    value=(
        "This month, focus on building a solid foundation and establishing "
        "credibility in the financial management niche. Provide valuable "
        "information, showcase the brand's personality, and introduce the "
        "Freelancer Invoice and Payment Tracker. Monitor the KPIs closely "
        "and adjust the strategy as needed. Next update: 1st of May."
    )
)
note_cell.alignment = Alignment(wrap_text=True, vertical="top")
note_cell.font = Font(italic=True)
ws4.merge_cells("A18:C18")
ws4.row_dimensions[18].height = 70

# ── Save ──────────────────────────────────────────────────────────────────
output_path = "output/velora/MONTHLY_PLAN_April2026.xlsx"
wb.save(output_path)
print(f"Excel file saved → {output_path}")
