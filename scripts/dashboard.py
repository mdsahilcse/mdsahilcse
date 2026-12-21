"""Render public GitHub data as standalone, script-free artwork for the README."""

from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
import json
import subprocess
import xml.etree.ElementTree as ET

LOGIN = "mdsahilcse"
OUT = Path("_site")
COLORS = ["#62ede0", "#a4a1ff", "#ffad79", "#ff83ac", "#7cbfff", "#ffda84"]
INK = "#f6f6ff"
MUTED = "#b7c7ed"
MONO = "SFMono-Regular,Consolas,'Liberation Mono',monospace"
QUERY = """
query ($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    following { totalCount }
    contributionsCollection {
      totalCommitContributions totalPullRequestContributions
      totalPullRequestReviewContributions totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
    repositories(first: 100, after: $cursor, privacy: PUBLIC, ownerAffiliations: OWNER) {
      pageInfo { hasNextPage endCursor }
      nodes { name isFork stargazerCount forkCount primaryLanguage { name } }
    }
  }
}
"""


def github():
    """Use only the access afforded by the Pages workflow's read-only token."""
    repos = []
    cursor = None
    while True:
        cmd = ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "login=" + LOGIN]
        if cursor:
            cmd.extend(("-f", "cursor=" + cursor))
        result = json.loads(subprocess.check_output(cmd, text=True, timeout=45))
        if result.get("errors"):
            raise ValueError("GitHub returned incomplete data")
        user = result["data"]["user"]
        conn = user["repositories"]
        repos.extend(conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            return user, repos
        cursor = conn["pageInfo"]["endCursor"]


def streaks(days):
    """Count consecutive active dates in the displayed year, including today if active."""
    best = current = 0
    for day in days:
        current = current + 1 if day["contributionCount"] else 0
        best = max(best, current)
    return current, best


def label(x, y, value, size=24, color=INK, weight=500, anchor="start", mono=False):
    attrs = f' font-family="{MONO}"' if mono else ""
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}"'
            f' font-weight="{weight}" fill="{color}"{attrs}>{escape(str(value))}</text>')


def panel(title, height, body):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}"
 viewBox="0 0 1200 {height}" role="img">
<title>{escape(title)}</title>
<defs>
 <linearGradient id="night" x2="1" y2="1">
  <stop stop-color="#0a102b"/><stop offset=".65" stop-color="#151d41"/>
  <stop offset="1" stop-color="#101630"/>
 </linearGradient>
 <linearGradient id="jet"><stop stop-color="#fd838f" stop-opacity="0"/>
  <stop offset="1" stop-color="#ffd584"/></linearGradient>
</defs>
<style>
svg{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}}
@keyframes twinkle{{50%{{opacity:.54}}}}
@keyframes draw{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes thrust{{to{{transform:scaleX(.62)}}}}
@keyframes bars{{to{{transform:scaleY(.32)}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}} .fly{{display:none}}}}
</style>
<rect width="1200" height="{height}" rx="24" fill="url(#night)"/>
{''.join(body)}
</svg>"""


def contribution_map(weeks):
    # Each column is one week. The rocket tracks the busiest weekday in each column.
    grid = []
    step = 1110 / len(weeks)
    size = round(step - 4, 2)
    palette = dict(zip(("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE",
                        "THIRD_QUARTILE", "FOURTH_QUARTILE"),
                       ("#263357", "#44788d", "#33baba", "#61e7d4", "#ffe298")))
    last_month = -4
    frames = []
    for i, week in enumerate(weeks):
        x = round(47 + i * step, 2)
        days = week["contributionDays"]
        for day in days:
            d = date.fromisoformat(day["date"])
            if d.day == 1 and i - last_month >= 3 and i < len(weeks) - 2:
                grid.append(label(x, 236, d.strftime("%b"), 20, MUTED, mono=True))
                last_month = i
            count = day["contributionCount"]
            y = 254 + day["weekday"] * 21
            effect = f' style="animation:twinkle 4s ease-in-out -{i%13*.3:.1f}s infinite"' if count else ""
            grid.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="4" '
                        f'fill="{palette[day["contributionLevel"]]}"{effect}>'
                        f'<title>{d} · {count}</title></rect>\n')
        peak = max(days, key=lambda d: d["contributionCount"])
        if peak["contributionCount"]:
            row = peak["weekday"]
        else:
            row = [3, 4, 5, 5, 4, 3, 2, 1, 1, 2][i % 10]
        frames.append(f'{(i+1)*100/(len(weeks)+1):.3f}%{{transform:translate({x+8:.2f}px,{262+21*row}px)}}')
    grid.append('<style>@keyframes flight{0%{transform:translate(-42px,325px)}'
                + "".join(frames) + '100%{transform:translate(1290px,325px)}}'
                '.fly{animation:flight 18s linear infinite}</style>')
    grid.append("""<g class="fly" transform="translate(-100 0)">
    <g style="animation:thrust .23s steps(3) infinite alternate">
      <path fill="url(#jet)" d="M-112 -3H-30V-7H-11V7H-30V3H-112Z"/>
      <path fill="#fff3b0" d="M-35 -2H-14V2H-35Z"/>
    </g>
    <path fill="#ff796c" d="M-14 -5V-15H-6V-12H-2V-8H15V8H-2V12H-6V15H-14V5Z"/>
    <path fill="#f9fbff" d="M-15 -7H13V-4H18V4H13V7H-15Z"/>
    <path fill="#5481e9" d="M-18 -7H-13V7H-18ZM1 -5H9V4H1Z"/>
    <path fill="#75fff6" d="M1 -5H6V0H1Z"/>
    </g>""")
    return grid


def language_mix(repos):
    # One vote per original public project with a detected primary language.
    mix = Counter(r["primaryLanguage"]["name"] for r in repos
                  if r["name"] != LOGIN and not r["isFork"] and r["primaryLanguage"])
    n = sum(mix.values())
    items = sorted(mix.items(), key=lambda item: (-item[1], item[0]))
    if len(items) > 6:
        items = items[:5] + [("Other", sum(count for _, count in items[5:]))]
    return n, items


def headline(x, y, text):
    return label(x, y, text, 32, INK, 700)


def overview(user, repos):
    activity = user["contributionsCollection"]
    calendar = activity["contributionCalendar"]
    weeks = calendar["weeks"]
    days = [day for w in weeks for day in w["contributionDays"]]
    current, best = streaks(days)
    total = calendar["totalContributions"]
    if len(days) < 360 or total != sum(d["contributionCount"] for d in days):
        raise ValueError("Incomplete contribution calendar")
    updated = date.fromisoformat(days[-1]["date"]).strftime("%d %b %Y")
    body = ['<g transform="translate(47 53)">']
    for j, h in enumerate((14, 26, 38, 20, 30, 12)):
        body.append(f'<rect x="{j*8}" y="{-h/2}" width="5" height="{h}" rx="2" '
                    f'fill="{COLORS[0]}" style="animation:bars {1+j*.13}s ease-in-out infinite alternate"/>')
    body.extend(["</g>", headline(112, 64, "GitHub activity"),
                 label(1153, 62, "Past year  /  " + updated, 22, MUTED, anchor="end", mono=True)])
    cells = [(total, "Contributions"), (activity["totalCommitContributions"], "Commits"),
             (sum(1 for day in days if day["contributionCount"]), "Active days"),
             (current, "Current streak"), (best, "Best streak")]
    for i, (num, title) in enumerate(cells):
        x = 154 + i*223
        if i:
            body.append(f'<path d="M{x-111} 102v76" stroke="#344163" stroke-width="2"/>')
        body.append(label(x, 142, f"{num:,}", 52, COLORS[i], 700, "middle"))
        body.append(label(x, 178, title, 23, INK, anchor="middle"))
    body.extend(contribution_map(weeks))
    body.append('<path d="M47 434H1153" stroke="#354166" stroke-width="2"/>')
    n, mix = language_mix(repos)
    body.extend((headline(47, 494, "Primary languages"),
                 label(1153, 494, f"By project  /  {n} classified", 22, MUTED, anchor="end", mono=True)))
    x = 47
    body.append('<g style="animation:draw 1.25s ease-out;transform-origin:47px 0">')
    for i, (_, count) in enumerate(mix):
        width = (1106 - (len(mix)-1)*6)*count/n
        body.append(f'<rect x="{x:.1f}" y="524" width="{width:.1f}" height="19" rx="6" fill="{COLORS[i]}"/>')
        x += width + 6
    body.append('</g>')
    for i, (lang, count) in enumerate(mix):
        x, y = 47 + i%3*385, 594 + (i//3)*49
        body.extend((f'<circle cx="{x+9}" cy="{y-9}" r="8" fill="{COLORS[i]}"/>',
                     label(x+32, y, lang, 25, INK, 600),
                     label(x+332, y, f"{100*count/n:.0f}%", 24, MUTED, anchor="end", mono=True)))
    return panel(f"{LOGIN} · {total} contributions over the past year · {updated}", 684, body)


def more_stats(user, repos):
    c = user["contributionsCollection"]
    days = [d["contributionCount"] for w in c["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]
    return [
        ("Public profile", [
            ("Repositories", len(repos)),
            ("Stars received", sum(r["stargazerCount"] for r in repos)),
            ("Forks received", sum(r["forkCount"] for r in repos)),
            ("Followers", user["followers"]["totalCount"]),
            ("Following", user["following"]["totalCount"]),
        ]),
        ("Past year", [
            ("Pull requests", c["totalPullRequestContributions"]),
            ("Reviews", c["totalPullRequestReviewContributions"]),
            ("Issues opened", c["totalIssueContributions"]),
            ("Best day", max(days)),
            ("Last 30 days", sum(days[-30:])),
        ]),
    ]


def detail_card(sections):
    body = []
    for j, (heading, rows) in enumerate(sections):
        y = 60 + j * 180
        body.append(headline(47, y, heading))
        for i, (title, value) in enumerate(rows):
            x = 154 + i * 223
            body.append(label(x, y+65, f"{value:,}", 43, COLORS[i], 700, "middle"))
            body.append(label(x, y+105, title, 23, INK, anchor="middle"))
    body.append('<path d="M47 201H1153" stroke="#354166" stroke-width="2"/>')
    return panel("Repository totals and contribution details", 388, body)


def index_page(user, repos, sections):
    """Readable text alternative for phones and screen readers."""
    c = user["contributionsCollection"]
    calendar = c["contributionCalendar"]
    days = [d for w in calendar["weeks"] for d in w["contributionDays"]]
    current, best = streaks(days)
    n, mix = language_mix(repos)
    tables = [
        ("Activity over the past year", [
            ("Contributions", calendar["totalContributions"]),
            ("Commits", c["totalCommitContributions"]),
            ("Days with contributions", sum(d["contributionCount"] > 0 for d in days)),
            ("Current streak in days", current), ("Longest streak in days", best),
        ]),
        ("Projects by primary language", mix),
        *sections,
    ]
    body = []
    for heading, rows in tables:
        body.append(f'<section><h2>{heading}</h2><dl>')
        for name, value in rows:
            body.append(f'<dt>{escape(name)}</dt><dd>{value:,}</dd>')
        body.append('</dl></section>')
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Md Sahil · GitHub activity</title>
<style>
body{{font:1rem/1.6 system-ui,sans-serif;color:#ecf2ff;background:#080e24;margin:0 auto;
max-width:950px;padding:clamp(16px,4vw,46px)}}a{{color:#62ede0}}img{{width:100%;display:block}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,335px),1fr));gap:18px;margin:24px 0}}
section{{background:#121b3c;border-radius:14px;padding:10px 25px}}
h1{{font-size:1.8rem;margin:15px 0 0}}h2{{font-size:1.12rem;color:#a4dfff}}
dl{{display:grid;grid-template-columns:1fr auto;gap:6px}}dd{{text-align:right;font-weight:650;color:#72eee3}}
p{{color:#c5cfee}}nav{{margin:0 0 16px}}
</style>
<nav><a href="https://github.com/{LOGIN}">← @{LOGIN} on GitHub</a></nav>
<img src="activity.svg" alt="Animated contribution calendar and language mix. Full figures follow.">
<h1>Md Sahil · GitHub stats</h1>
<p>{days[0]["date"]} to {days[-1]["date"]} · Updated daily from the GitHub API</p>
<main>{''.join(body)}</main>
<p>The chart counts each of my {n} public projects with a detected primary language once.
It excludes forks and this profile. Streaks count consecutive days with contributions in the period shown.
Best day and last 30 days count contributions.</p>
<a href="https://github.com/{LOGIN}/{LOGIN}/blob/main/scripts/dashboard.py">How the stats are calculated</a>
</html>"""


if __name__ == "__main__":
    user, repos = github()
    sections = more_stats(user, repos)
    OUT.mkdir(exist_ok=True)
    for name, svg in [("activity", overview(user, repos)), ("more", detail_card(sections))]:
        ET.fromstring(svg)
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
    (OUT / "index.html").write_text(index_page(user, repos, sections), encoding="utf-8")
