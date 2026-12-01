#!/usr/bin/env python3
"""Generate two SVGs for your profile README (black background, orange cells):
  heatmap.svg  - contribution heatmap for the current month (or last N months)
  total.svg    - total contributions card
  commits.svg  - total commits card

Env vars:
  GH_TOKEN        token for the GitHub GraphQL API
  GH_USER         GitHub username
  HEATMAP_RANGE   "month" (current calendar month, default) or "months"
  HEATMAP_MONTHS  used when HEATMAP_RANGE=months (default 4)
  HEATMAP_MOCK=1  random data for local testing (no network)
  OUT_DIR         output folder (default: current folder)
"""
import json
import os
import random
import urllib.request
from datetime import date, datetime, timedelta, timezone

USER = os.environ.get("GH_USER", "rahullodhi12")
RANGE = os.environ.get("HEATMAP_RANGE", "month")
MONTHS = int(os.environ.get("HEATMAP_MONTHS", "4"))
OUT_DIR = os.environ.get("OUT_DIR", ".")

BG, BORDER, TEXT, TITLE = "#000000", "#2b2b2b", "#a0a0a0", "#ff9d1a"
LEVELS = ["#1c1c1c", "#5c3000", "#a85a00", "#ff8c00", "#ffb84d"]
LEVEL_INDEX = {"NONE": 0, "FIRST_QUARTER": 1, "SECOND_QUARTER": 2,
               "THIRD_QUARTER": 3, "FOURTH_QUARTER": 4}
CELL, GAP = 14, 4
STEP = CELL + GAP
LEFT, TOP = 40, 46
FONT = 'font-family="Segoe UI,Helvetica,Arial,sans-serif"'


def months_back(d: date, n: int) -> date:
    y, m = d.year, d.month - n
    while m <= 0:
        m += 12
        y -= 1
    dim = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28,
           31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, dim))


def fetch(start: date, end: date):
    query = """
    query($login:String!, $from:DateTime!, $to:DateTime!) {
      user(login:$login) {
        contributionsCollection(from:$from, to:$to) {
          totalCommitContributions
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount contributionLevel } }
          }
        }
      }
    }"""
    variables = {
        "login": USER,
        "from": datetime.combine(start, datetime.min.time(), timezone.utc).isoformat(),
        "to": datetime.combine(end, datetime.max.time(), timezone.utc).isoformat(),
    }
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GH_TOKEN']}",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data or not data["data"]["user"]:
        raise SystemExit(f"GraphQL error: {data.get('errors', 'user not found')}")
    coll = data["data"]["user"]["contributionsCollection"]
    cal = coll["contributionCalendar"]
    days = {}
    for w in cal["weeks"]:
        for d in w["contributionDays"]:
            days[date.fromisoformat(d["date"])] = (
                d["contributionCount"], LEVEL_INDEX.get(d["contributionLevel"], 0))
    # Don't trust the API's calendar total: sum only the days inside [start, end]
    total = sum(count for d, (count, _) in days.items() if start <= d <= end)
    print(f"API totalContributions={cal['totalContributions']}, "
          f"summed for {start}..{end}={total}, commits={coll['totalCommitContributions']}")
    return days, total, coll["totalCommitContributions"]


def mock(start: date, end: date):
    random.seed(7)
    days, total, d = {}, 0, start
    while d <= end:
        c = random.choice([0, 0, 0, 1, 2, 3, 5, 8])
        days[d] = (c, 0 if c == 0 else min(4, 1 + c // 3))
        total += c
        d += timedelta(days=1)
    return days, total, int(total * 0.7)


def render_heatmap(days, total, start, end, label):
    grid_start = start - timedelta(days=(start.weekday() + 1) % 7)  # Sunday on/before start
    n_weeks = ((end - grid_start).days // 7) + 1
    width = max(LEFT + n_weeks * STEP + 24, 300)
    height = TOP + 7 * STEP + 52
    small = f'{FONT} font-size="10" fill="{TEXT}"'
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="GitHub contributions {label}">',
        f'<rect x="0.5" y="0.5" width="{width-1}" height="{height-1}" rx="8" fill="{BG}" stroke="{BORDER}"/>',
        f'<text x="20" y="26" fill="{TITLE}" {FONT} font-size="14" font-weight="600">'
        f'{total} contributions {label}</text>',
    ]
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        o.append(f'<text x="14" y="{TOP + row*STEP + 11}" {small}>{name}</text>')
    last_month = None
    for w in range(n_weeks):
        ws = grid_start + timedelta(days=7 * w)
        if ws.month != last_month and ws >= start - timedelta(days=6):
            o.append(f'<text x="{LEFT + w*STEP}" y="{TOP - 8}" {small}>{ws.strftime("%b")}</text>')
            last_month = ws.month
    for w in range(n_weeks):
        for r in range(7):
            d = grid_start + timedelta(days=7 * w + r)
            if d < start or d > end:
                continue
            count, level = days.get(d, (0, 0))
            tip = f'{count} contribution{"s" if count != 1 else ""} on {d.strftime("%b %d, %Y")}'
            o.append(f'<rect x="{LEFT + w*STEP}" y="{TOP + r*STEP}" width="{CELL}" height="{CELL}" '
                     f'rx="3" fill="{LEVELS[level]}"><title>{tip}</title></rect>')
    ly, lx = TOP + 7 * STEP + 18, width - 24 - 5 * STEP - 70
    o.append(f'<text x="{lx}" y="{ly+11}" {small}>Less</text>')
    for i, c in enumerate(LEVELS):
        o.append(f'<rect x="{lx + 30 + i*STEP}" y="{ly}" width="{CELL}" height="{CELL}" rx="3" fill="{c}"/>')
    o.append(f'<text x="{lx + 34 + 5*STEP}" y="{ly+11}" {small}>More</text>')
    o.append("</svg>")
    return "\n".join(o)


def render_card(title, value, label):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="224" viewBox="0 0 200 224" role="img" aria-label="{value} {title} {label}">
<rect x="0.5" y="0.5" width="199" height="223" rx="8" fill="{BG}" stroke="{BORDER}"/>
<text x="100" y="78" text-anchor="middle" fill="{TEXT}" {FONT} font-size="14">{title}</text>
<text x="100" y="138" text-anchor="middle" fill="{TITLE}" {FONT} font-size="54" font-weight="700">{value}</text>
<text x="100" y="168" text-anchor="middle" fill="{TEXT}" {FONT} font-size="13">{label}</text>
</svg>'''


def main():
    end = date.today()
    if RANGE == "month":
        start, label = end.replace(day=1), f"in {end.strftime('%b %Y')}"
    else:
        start, label = months_back(end, MONTHS), f"in the last {MONTHS} months"
    days, total, commits = mock(start, end) if os.environ.get("HEATMAP_MOCK") else fetch(start, end)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "heatmap.svg"), "w", encoding="utf-8") as f:
        f.write(render_heatmap(days, total, start, end, label))
    with open(os.path.join(OUT_DIR, "total.svg"), "w", encoding="utf-8") as f:
        f.write(render_card("Total Contributions", total, label))
    with open(os.path.join(OUT_DIR, "commits.svg"), "w", encoding="utf-8") as f:
        f.write(render_card("Total Commits", commits, label))
    print(f"Wrote heatmap.svg, total.svg, commits.svg: {total} contributions, {commits} commits, {start} to {end}")


if __name__ == "__main__":
    main()
