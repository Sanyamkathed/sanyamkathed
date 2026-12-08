#!/usr/bin/env python3
"""Generate animated GitHub profile cards (stats, languages, activity) as SVG.

Runs in GitHub Actions with GITHUB_TOKEN; no third-party services needed.
Usage: python3 generate_cards.py <username> <out_dir>
"""
import datetime as dt
import json
import math
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

API = "https://api.github.com/graphql"
FONT = "'Segoe UI', Ubuntu, -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif"

THEMES = {
    "dark": {
        "bg1": "#0b1020", "bg2": "#111a33", "border": "#26304d",
        "title": "#e6edf3", "text": "#c9d1d9", "muted": "#8b96ad",
        "accent": "#22d3ee", "accent2": "#a78bfa", "grid": "#1f2944",
        "track": "#1c2541",
    },
    "light": {
        "bg1": "#ffffff", "bg2": "#f5f8ff", "border": "#d8dee9",
        "title": "#0f172a", "text": "#1e293b", "muted": "#64748b",
        "accent": "#0891b2", "accent2": "#7c3aed", "grid": "#e5e9f2",
        "track": "#e8edf6",
    },
}

# Simple 16x16 icon paths (Octicon-style)
ICONS = {
    "flame": "M7.998 14.5c2.832 0 5-1.98 5-4.5 0-1.463-.68-2.19-1.879-3.383l-.036-.037c-1.013-1.008-2.3-2.29-2.834-4.434-.322.256-.63.579-.864.953-.432.696-.621 1.58-.046 2.73.473.947.67 2.284-.278 3.232-.61.61-1.545.84-2.342.426a2.13 2.13 0 0 1-.807-.766c-.398.585-.604 1.212-.604 1.779 0 2.52 2.168 4.5 5 4.5Z",
    "trophy": "M3.217 6.962A3.75 3.75 0 0 1 0 3.25v-.5C0 1.784.784 1 1.75 1h1.356c.228-.465.652-1 1.394-1h7c.742 0 1.166.535 1.394 1h1.356c.966 0 1.75.784 1.75 1.75v.5a3.75 3.75 0 0 1-3.217 3.712 5.014 5.014 0 0 1-2.771 3.117l.445 1.335c.098.294.263.562.48.78l.69.689a.75.75 0 0 1-.53 1.28H4.879a.75.75 0 0 1-.53-1.28l.69-.69c.217-.217.382-.485.48-.779l.445-1.335a5.014 5.014 0 0 1-2.747-3.117Z",
    "commit": "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
    "star": "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
    "repo": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
    "pr": "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z",
    "calendar": "M4.75 0a.75.75 0 0 1 .75.75V2h5V.75a.75.75 0 0 1 1.5 0V2h1.25c.966 0 1.75.784 1.75 1.75v10.5A1.75 1.75 0 0 1 13.25 16H2.75A1.75 1.75 0 0 1 1 14.25V3.75C1 2.784 1.784 2 2.75 2H4V.75A.75.75 0 0 1 4.75 0ZM2.5 7.5v6.75c0 .138.112.25.25.25h10.5a.25.25 0 0 0 .25-.25V7.5Z",
}


def gql(query, variables, token):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.load(r)
    if out.get("errors"):
        raise RuntimeError(out["errors"])
    return out["data"]


def fetch(username, token):
    base = gql(
        """query($login:String!){ user(login:$login){
            name login createdAt followers{totalCount}
            pullRequests{totalCount} issues{totalCount}
            repositories(ownerAffiliations:OWNER, isFork:false, first:100, privacy:PUBLIC){
              totalCount
              nodes{ name stargazerCount forkCount
                languages(first:10, orderBy:{field:SIZE, direction:DESC}){
                  edges{ size node{ name color } } } } } } }""",
        {"login": username}, token)["user"]

    created = dt.datetime.fromisoformat(base["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    days, totals = {}, {"contrib": 0, "commits": 0, "prs": 0, "issues": 0, "reviews": 0, "private": 0}
    q = """query($login:String!,$from:DateTime!,$to:DateTime!){ user(login:$login){
        contributionsCollection(from:$from,to:$to){
          totalCommitContributions totalPullRequestContributions totalIssueContributions
          totalPullRequestReviewContributions restrictedContributionsCount
          contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }"""
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        c = gql(q, {"login": username, "from": start.isoformat(), "to": end.isoformat()}, token)
        c = c["user"]["contributionsCollection"]
        totals["contrib"] += c["contributionCalendar"]["totalContributions"]
        totals["commits"] += c["totalCommitContributions"]
        totals["prs"] += c["totalPullRequestContributions"]
        totals["issues"] += c["totalIssueContributions"]
        totals["reviews"] += c["totalPullRequestReviewContributions"]
        totals["private"] += c["restrictedContributionsCount"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]

    # last-year calendar (exactly what GitHub's graph shows)
    last = gql(
        """query($login:String!){ user(login:$login){ contributionsCollection{
            contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } } } } }""",
        {"login": username}, token)["user"]["contributionsCollection"]["contributionCalendar"]

    return base, totals, days, last


def streaks(days):
    if not days:
        return 0, 0, None
    dates = sorted(days)
    today = dt.date.fromisoformat(dates[-1])
    longest = run = 0
    best_end = None
    for d in dates:
        if days[d] > 0:
            run += 1
            if run > longest:
                longest, best_end = run, d
        else:
            run = 0
    cur = 0
    day = today
    if days.get(day.isoformat(), 0) == 0:  # today not counted yet
        day -= dt.timedelta(days=1)
    while days.get(day.isoformat(), 0) > 0:
        cur += 1
        day -= dt.timedelta(days=1)
    return cur, longest, best_end


def fmt(n):
    if n >= 10000:
        return f"{n/1000:.1f}k"
    return f"{n:,}"


def card_shell(w, h, t, body, extra_css=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" role="img">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{t['bg1']}"/><stop offset="100%" stop-color="{t['bg2']}"/>
  </linearGradient>
  <linearGradient id="acc" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{t['accent']}"/><stop offset="100%" stop-color="{t['accent2']}"/>
  </linearGradient>
</defs>
<style>
  text {{ font-family: {FONT}; }}
  .title {{ font-size: 17px; font-weight: 700; fill: {t['title']}; }}
  .label {{ font-size: 13.5px; fill: {t['text']}; }}
  .value {{ font-size: 13.5px; font-weight: 700; fill: {t['title']}; }}
  .muted {{ font-size: 11.5px; fill: {t['muted']}; }}
  .fade {{ opacity: 0; animation: fade .6s ease-out forwards; }}
  @keyframes fade {{ from {{ opacity: 0; transform: translateX(-6px); }} to {{ opacity: 1; transform: none; }} }}
  {extra_css}
</style>
<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="12" fill="url(#bg)" stroke="{t['border']}"/>
{body}
</svg>
"""


def stats_card(base, totals, days, last, t):
    cur, longest, _ = streaks(days)
    last_days = [d for w in last["weeks"] for d in w["contributionDays"]]
    active = sum(1 for d in last_days if d["contributionCount"] > 0)
    best = max(days.items(), key=lambda kv: kv[1]) if days else ("", 0)
    months = {}
    for d, c in days.items():
        months[d[:7]] = months.get(d[:7], 0) + c
    top_month = max(months.items(), key=lambda kv: kv[1]) if months else ("2000-01", 0)
    top_month_name = dt.date.fromisoformat(top_month[0] + "-01").strftime("%b %Y")
    streak_row = (("flame", "Current Streak", f"{cur} days") if cur >= 3
                  else ("trophy", "Longest Streak", f"{longest} days"))
    rows = [
        ("calendar", "Contributions (last year)", fmt(last["totalContributions"])),
        ("commit", "Active Days (last year)", f"{active}"),
        streak_row,
        ("star", "Best Day", f"{best[1]} contributions"),
        ("flame", "Most Active Month", f"{top_month_name} ({fmt(top_month[1])})"),
        ("repo", "Public Repositories", fmt(base["repositories"]["totalCount"])),
    ]
    if cur >= 3:  # show both streaks when there is a live one
        rows.insert(3, ("trophy", "Longest Streak", f"{longest} days"))
        rows.pop()
    body = [f'<text x="25" y="36" class="title fade">{escape((base["name"] or base["login"]).split()[0])}\'s GitHub Stats</text>']
    for i, (icon, label, value) in enumerate(rows):
        y = 70 + i * 27
        delay = 0.15 + i * 0.12
        body.append(
            f'<g class="fade" style="animation-delay:{delay:.2f}s">'
            f'<svg x="25" y="{y-12}" width="15" height="15" viewBox="0 0 16 16"><path fill="{t["accent"]}" d="{ICONS[icon]}"/></svg>'
            f'<text x="48" y="{y}" class="label">{escape(label)}:</text>'
            f'<text x="230" y="{y}" class="value">{escape(value)}</text></g>')

    # animated ring with all-time contributions
    total = totals["contrib"]
    cx, cy, r = 415, 118, 52
    circ = 2 * math.pi * r
    body.append(f"""
<g class="fade" style="animation-delay:.3s">
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="{t['track']}" stroke-width="9"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="url(#acc)" stroke-width="9" stroke-linecap="round"
    stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}" transform="rotate(-90 {cx} {cy})" class="ring"/>
  <text x="{cx}" y="{cy+4}" text-anchor="middle" style="font-size:26px;font-weight:800;fill:{t['title']}">{fmt(total)}</text>
  <text x="{cx}" y="{cy+24}" text-anchor="middle" class="muted">contributions</text>
  <text x="{cx}" y="{cy-r-14}" text-anchor="middle" class="muted">all-time</text>
</g>""")
    css = (f".ring {{ animation: ring 1.6s cubic-bezier(.3,.8,.3,1) .4s forwards; }}"
           f"@keyframes ring {{ to {{ stroke-dashoffset: {circ*0.06:.1f}; }} }}")
    return card_shell(495, 225, t, "\n".join(body), css)


def langs_card(base, t):
    agg = {}
    for repo in base["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            a = agg.setdefault(n, {"size": 0, "count": 0, "color": e["node"]["color"] or "#8b96ad"})
            a["size"] += e["size"]
            a["count"] += 1
    # weight like github-readme-stats (size^0.5 * count^0.5) so notebooks don't drown everything
    scored = sorted(((math.sqrt(v["size"]) * math.sqrt(v["count"]), k, v["color"]) for k, v in agg.items()), reverse=True)[:6]
    total = sum(s for s, _, _ in scored) or 1
    body = ['<text x="25" y="36" class="title fade">Most Used Languages</text>']
    bx, bw = 175, 240
    for i, (s, name, color) in enumerate(scored):
        y = 70 + i * 27
        pct = 100 * s / total
        delay = 0.15 + i * 0.12
        body.append(
            f'<g class="fade" style="animation-delay:{delay:.2f}s">'
            f'<circle cx="31" cy="{y-4.5}" r="5.5" fill="{color}"/>'
            f'<text x="45" y="{y}" class="label">{escape(name)}</text>'
            f'<rect x="{bx}" y="{y-9}" width="{bw}" height="8" rx="4" fill="{t["track"]}"/>'
            f'<rect x="{bx}" y="{y-9}" width="{max(bw*pct/100, 8):.1f}" height="8" rx="4" fill="{color}" '
            f'class="grow" style="animation-delay:{delay+0.2:.2f}s"/>'
            f'<text x="470" y="{y}" text-anchor="end" class="muted">{pct:.1f}%</text></g>')
    css = (".grow { transform-box: fill-box; transform-origin: left; transform: scaleX(0);"
           " animation: grow 1.1s cubic-bezier(.3,.8,.3,1) forwards; }"
           "@keyframes grow { to { transform: scaleX(1); } }")
    return card_shell(495, 225, t, "\n".join(body), css)


def smooth_path(pts):
    if len(pts) < 2:
        return ""
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[i - 1] if i else pts[i]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[i + 2] if i + 2 < len(pts) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def activity_card(last, base, t):
    weeks = last["weeks"]
    sums = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    starts = [w["contributionDays"][0]["date"] for w in weeks]
    W, H = 1000, 300
    L, R, T, B = 60, 30, 70, 50
    pw, ph = W - L - R, H - T - B
    top = max(sums) or 1
    step = 10 ** max(0, int(math.log10(top)))
    nice = math.ceil(top / step) * step
    if nice / step <= 3:
        step /= 2
    ymax = max(nice, 1)
    n = len(sums)
    pts = [(L + pw * i / max(n - 1, 1), T + ph * (1 - v / ymax)) for i, v in enumerate(sums)]
    line = smooth_path(pts)
    area = line + f" L{pts[-1][0]:.1f},{T+ph} L{pts[0][0]:.1f},{T+ph} Z"

    body = [f"""<defs>
  <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="{t['accent']}" stop-opacity=".45"/>
    <stop offset="100%" stop-color="{t['accent2']}" stop-opacity="0"/>
  </linearGradient>
</defs>""",
            f'<text x="{L-35}" y="38" class="title fade">Contribution Activity</text>',
            f'<text x="{W-R}" y="38" text-anchor="end" class="muted fade" style="font-size:13px">'
            f'<tspan style="font-weight:700;fill:{t["title"]}">{last["totalContributions"]:,}</tspan> contributions in the last year · weekly totals</text>']
    # grid
    v = 0
    while v <= ymax + 1e-9:
        y = T + ph * (1 - v / ymax)
        body.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W-R}" y2="{y:.1f}" stroke="{t["grid"]}" stroke-dasharray="3 5"/>')
        body.append(f'<text x="{L-12}" y="{y+4:.1f}" text-anchor="end" class="muted">{int(v)}</text>')
        v += step
    # month labels
    seen = set()
    for i, s in enumerate(starts):
        d = dt.date.fromisoformat(s)
        key = (d.year, d.month)
        if key in seen or d.day > 7:
            continue
        seen.add(key)
        x = L + pw * i / max(n - 1, 1)
        body.append(f'<text x="{x:.1f}" y="{H-B+22}" text-anchor="middle" class="muted">{d.strftime("%b")}</text>')
    body.append(f'<path d="{area}" fill="url(#area)" class="areafade"/>')
    body.append(f'<path d="{line}" stroke="url(#acc)" stroke-width="3" stroke-linecap="round" fill="none" '
                f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" class="draw"/>')
    # peak marker
    pi = max(range(n), key=lambda i: sums[i])
    px, py = pts[pi]
    body.append(f'<g class="pop"><circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{t["accent"]}" stroke="{t["bg1"]}" stroke-width="2"/>'
                f'<text x="{px:.1f}" y="{py-12:.1f}" text-anchor="middle" class="value" style="font-size:12px">{sums[pi]}</text></g>')
    css = (".draw { animation: draw 2.4s ease-in-out .2s forwards; }"
           "@keyframes draw { to { stroke-dashoffset: 0; } }"
           ".areafade { opacity: 0; animation: af 1.2s ease-out 1.4s forwards; } @keyframes af { to { opacity: 1; } }"
           ".pop { opacity: 0; animation: af .5s ease-out 2.5s forwards; }")
    return card_shell(W, H, t, "\n".join(body), css)


def main():
    username, out = sys.argv[1], sys.argv[2]
    token = os.environ["GITHUB_TOKEN"]
    os.makedirs(out, exist_ok=True)
    base, totals, days, last = fetch(username, token)
    for name, t in THEMES.items():
        for kind, svg in (("stats", stats_card(base, totals, days, last, t)),
                          ("languages", langs_card(base, t)),
                          ("activity", activity_card(last, base, t))):
            with open(os.path.join(out, f"{kind}-{name}.svg"), "w", encoding="utf-8") as f:
                f.write(svg)
    print(json.dumps({"total": totals["contrib"], "last_year": last["totalContributions"],
                      "streaks": streaks(days)[:2]}, default=str))


if __name__ == "__main__":
    main()
