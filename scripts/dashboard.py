"""Render public GitHub data as standalone, script-free artwork for the README."""

from collections import Counter
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape
from pathlib import Path
import argparse
import json
import os
import subprocess
import xml.etree.ElementTree as ET

LOGIN = "mdsahilcse"
OUT = Path("_site")
COLORS = ["#8ff6be", "#ffd47a", "#ff9460", "#74dcd6", "#bbde83", "#eca6b0"]
INK = "#f4fff4"
MUTED = "#bad8ca"
MONO = "SFMono-Regular,Consolas,'Liberation Mono',monospace"
QUERY = """
query ($login: String!, $cursor: String, $start: DateTime!, $end: DateTime!) {
  user(login: $login) {
    followers { totalCount }
    following { totalCount }
    contributionsCollection(from: $start, to: $end) {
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


def github(day):
    """Use only the access afforded by the Pages workflow's read-only token."""
    start = day - timedelta(days=365)
    repos = []
    cursor = None
    while True:
        cmd = ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "login=" + LOGIN,
               "-f", f"start={start}T00:00:00Z", "-f", f"end={day}T23:59:59Z"]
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


def add_commits(user, day, count):
    """Combine disjoint sources. Private contributions can also include non-commit activity."""
    c = user["contributionsCollection"]
    weeks = c["contributionCalendar"]["weeks"]
    first = weeks[0]["contributionDays"][0]["date"]
    last = weeks[-1]["contributionDays"][-1]["date"]
    if first != str(day - timedelta(days=365)) or last != str(day):
        raise ValueError("Commit and contribution windows differ")
    if count < 0:
        raise ValueError("Invalid additional commit count")
    c["displayCommits"] = c["totalCommitContributions"] + count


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
  <stop stop-color="#081f20"/><stop offset=".65" stop-color="#102f2a"/>
  <stop offset="1" stop-color="#0a2422"/>
 </linearGradient>
 <radialGradient id="glow">
  <stop stop-color="#fff8b2"/><stop offset=".32" stop-color="#ffd47a" stop-opacity=".55"/>
  <stop offset="1" stop-color="#ffd47a" stop-opacity="0"/>
 </radialGradient>
</defs>
<style>
svg{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}}
@keyframes twinkle{{50%{{opacity:.74}}}}
@keyframes draw{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
@keyframes flutter{{to{{transform:scaleY(.38)}}}}
@keyframes pulse{{to{{opacity:.6;transform:scale(.73)}}}}
@keyframes glint{{0%,60%,100%{{opacity:0}}80%{{opacity:1}}}}
@keyframes sprout{{to{{transform:rotate(6deg)}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}} .fly{{display:none}}}}
</style>
<rect width="1200" height="{height}" rx="24" fill="url(#night)"/>
{''.join(body)}
</svg>"""


def contribution_map(weeks):
    # Each column is one week. The firefly tracks its busiest day.
    grid = []
    step = 1110 / len(weeks)
    size = round(step - 4, 2)
    palette = dict(zip(("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE",
                        "THIRD_QUARTILE", "FOURTH_QUARTILE"),
                       ("#23463c", "#37775c", "#58b389", "#8ff6be", "#ffd47a")))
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
            grid.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" '
                        f'fill="{palette[day["contributionLevel"]]}"{effect}>'
                        f'<title>{d} · {count}</title></rect>\n')
        peak = max(days, key=lambda d: d["contributionCount"])
        if peak["contributionCount"]:
            row = peak["weekday"]
        else:
            row = [3, 4, 5, 5, 4, 3, 2, 1, 1, 2][i % 10]
        frames.append(f'{(i+1)*100/(len(weeks)+1):.3f}%{{transform:translate({x+8:.2f}px,{262+21*row}px)}}')
    grid.append('<style>@keyframes flight{0%{transform:translate(-42px,325px)}'
                + "".join(frames) + '100%{transform:translate(1250px,325px)}}'
                '.fly{animation:flight 18s linear infinite}</style>')
    # Delays make the sparks follow the same turns as the firefly.
    for i in range(1, 9):
        r = 3 if i < 4 else 2 if i < 7 else 1
        grid.append(f'<g class="fly" transform="translate(-100 0)" '
                    f'style="animation-delay:{-6+i*.17:.2f}s">'
                    f'<rect x="{-9-r}" y="{3-r}" width="{2*r}" height="{2*r}" '
                    f'fill="#ffd47a" opacity="{1-i*.09:.2f}"/></g>')
    grid.append("""<g class="fly" transform="translate(-100 0)" style="animation-delay:-6s">
      <g transform="translate(-9 3)">
        <circle r="37" fill="url(#glow)" style="animation:pulse .85s ease-in-out infinite alternate"/>
      </g>
      <g fill="#081f20" shape-rendering="crispEdges">
        <path d="M-18 0h3v-3h12v-3h6v-3h3v-3h3v3h3v-3h3v3h-3v3h3v3h3v9h-3v3H-3v3h-12V9h-3Z"/>
        <path fill="#ffd47a" d="M-15 0h9v9h-9v-3h-3V3h3Z"/>
        <path fill="#fffdda" d="M-15 0h6v6h-6ZM9 0h3v3H9Z"/>
        <path fill="#ff9460" d="M-3 0h3v6h-3Z"/>
        <g style="animation:flutter .115s steps(3) infinite alternate">
          <path fill="#74dcd6" d="M-3 0v-12h3v-6h6v9H3v6H0v3Z"/>
          <path fill="#c9fff0" d="M-3 0h-6v-3h-6v-3h-3v-6h9v3h3v3h3Z"/>
          <path fill="#f4fff4" d="M-18 -12h6v3h-6ZM0 -18h3v6H0Z"/>
        </g>
      </g>
      <g fill="#ffea97">
        <path d="M-30 -20h3v4h4v3h-4v4h-3v-4h-4v-3h4Z" style="animation:glint 1.8s infinite"/>
        <path d="M-51 14h3v3h3v3h-3v3h-3v-3h-3v-3h3Z" style="animation:glint 2.1s -.7s infinite"/>
      </g>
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
    body = ['''<g transform="translate(67 73)">
      <g style="animation:sprout 2.5s ease-in-out infinite alternate">
        <path fill="#58b389" d="M-4 0v-16h-4v-4h-4v-4h8v4h4v-8h4v12H0V0Z"/>
        <path fill="#8ff6be" d="M-4 -16h-12v-4h-4v-4h-4v-8h12v4h4v4h4Z"/>
        <path fill="#bbde83" d="M0 -24v-8h4v-4h4v-4h16v8h-4v4h-4v4Z"/>
        <path fill="#58b389" d="M-4 -16h-4v-4h-4v-4h4v4h4ZM4 -24v-4h4v-4h4v4H8v4Z"/>
      </g>
    </g>''', headline(112, 64, "GitHub activity"),
            label(1153, 62, "Past year  /  " + updated, 22, MUTED, anchor="end", mono=True)]
    cells = [(total, "Contributions"), (activity["displayCommits"], "Commits"),
             (sum(1 for day in days if day["contributionCount"]), "Active days"),
             (current, "Current streak"), (best, "Best streak")]
    for i, (num, title) in enumerate(cells):
        x = 154 + i*223
        if i:
            body.append(f'<path d="M{x-111} 102v76" stroke="#305548" stroke-width="2"/>')
        body.append(label(x, 142, f"{num:,}", 52, COLORS[i], 700, "middle"))
        body.append(label(x, 178, title, 23, INK, anchor="middle"))
    body.extend(contribution_map(weeks))
    body.append('<path d="M47 434H1153" stroke="#305548" stroke-width="2"/>')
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
    body.append('<path d="M47 201H1153" stroke="#305548" stroke-width="2"/>')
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
            ("Commits", c["displayCommits"]),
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
body{{font:1rem/1.6 system-ui,sans-serif;color:{INK};background:#081f20;margin:0 auto;
max-width:950px;padding:clamp(16px,4vw,46px)}}a{{color:#8ff6be}}img{{width:100%;display:block}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,335px),1fr));gap:18px;margin:24px 0}}
section{{background:#102f2a;border-radius:14px;padding:10px 25px}}
h1{{font-size:1.8rem;margin:15px 0 0}}h2{{font-size:1.12rem;color:#ffd47a}}
dl{{display:grid;grid-template-columns:1fr auto;gap:6px}}dd{{text-align:right;font-weight:650;color:#8ff6be}}
p{{color:{MUTED}}}nav{{margin:0 0 16px}}
</style>
<nav><a href="https://github.com/{LOGIN}">← @{LOGIN} on GitHub</a></nav>
<img src="activity.svg" alt="Animated contribution calendar and language mix. Full figures follow.">
<h1>Md Sahil · GitHub stats</h1>
<p>{days[0]["date"]} to {days[-1]["date"]} · Refreshed throughout the day · India Standard Time</p>
<main>{''.join(body)}</main>
<p>Commits include my public GitHub commits and my commits to one private repository,
including automated updates. Contributions also cover other activity such as creating repositories.</p>
<p>The chart counts each of my {n} public projects with a detected primary language once.
It excludes forks and this profile. Streaks count consecutive days with contributions in the period shown.
Best day and last 30 days count contributions.</p>
<a href="https://github.com/{LOGIN}/{LOGIN}/blob/main/scripts/dashboard.py">How the stats are calculated</a>
</html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count-file", type=Path, required=True, help="Rolling count from the read-only step")
    args = parser.parse_args()
    day = (date.fromisoformat(os.environ["STATS_DAY"]) if "STATS_DAY" in os.environ
           else datetime.now(ZoneInfo("Asia/Kolkata")).date())
    count = int(args.count_file.read_text().strip())
    user, repos = github(day)
    add_commits(user, day, count)
    sections = more_stats(user, repos)
    OUT.mkdir(exist_ok=True)
    for name, svg in [("activity", overview(user, repos)), ("more", detail_card(sections))]:
        ET.fromstring(svg)
        (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
    (OUT / "index.html").write_text(index_page(user, repos, sections), encoding="utf-8")
