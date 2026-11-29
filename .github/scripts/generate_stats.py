#!/usr/bin/env python3
"""Generate dark and light GitHub stats & top languages SVGs for the profile README."""

import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "Cyberking99")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT_DIR = Path(os.environ.get("OUTPUT_DIR", "dist"))

GRAPHQL_URL = "https://api.github.com/graphql"

USER_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    followers { totalCount }
    pullRequests(first: 1) { totalCount }
    issues(first: 1) { totalCount }
    repositoriesContributedTo(
      first: 1
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
    ) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
    }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
    ) {
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
      pageInfo {
        hasNextPage
        endCursor
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "title": "#58a6ff",
        "icon": "#58a6ff",
        "text": "#c9d1d9",
        "muted": "#8b949e",
        "ring_bg": "#21262d",
        "ring_fg": "#58a6ff",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "title": "#0969da",
        "icon": "#0969da",
        "text": "#1f2328",
        "muted": "#656d76",
        "ring_bg": "#eaeef2",
        "ring_fg": "#0969da",
    },
}


def graphql_request(query: str, variables: dict) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "profile-stats-generator",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(GRAPHQL_URL, data=payload, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data["data"]


def fetch_profile_data(username: str) -> dict:
    cursor = None
    repos = []
    user_meta = None

    while True:
        data = graphql_request(USER_QUERY, {"login": username, "cursor": cursor})
        user = data["user"]
        if user_meta is None:
            user_meta = user
        repo_conn = user["repositories"]
        repos.extend(repo_conn["nodes"])
        page_info = repo_conn["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        cursor = page_info["endCursor"]

    total_stars = sum(r["stargazerCount"] for r in repos)
    commits = (
        user_meta["contributionsCollection"]["totalCommitContributions"]
        + user_meta["contributionsCollection"]["restrictedContributionsCount"]
    )
    prs = user_meta["pullRequests"]["totalCount"]
    issues = user_meta["issues"]["totalCount"]
    contributed_to = user_meta["repositoriesContributedTo"]["totalCount"]
    followers = user_meta["followers"]["totalCount"]

    lang_totals: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            lang_name = edge["node"]["name"]
            lang_totals[lang_name] = lang_totals.get(lang_name, 0) + edge["size"]
            lang_colors[lang_name] = edge["node"]["color"] or "#8b949e"

    top_langs = sorted(lang_totals.items(), key=lambda item: -item[1])[:8]
    total_lang_bytes = sum(size for _, size in top_langs) or 1
    languages = [
        {
            "name": name,
            "pct": (size / total_lang_bytes) * 100.0,
            "color": lang_colors[name],
        }
        for name, size in top_langs
    ]

    return {
        "display_name": user_meta["name"] or user_meta["login"],
        "stars": total_stars,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "contributed_to": contributed_to,
        "followers": followers,
        "languages": languages,
    }


def compute_rank(stats: dict) -> tuple[str, float]:
    """Compute a normalized activity score (0..1) and rank grade."""
    # Log-scaled weighted contributions similar to github-readme-stats
    score = (
        math.log1p(stats["commits"]) * 2.2
        + math.log1p(stats["prs"]) * 2.4
        + math.log1p(stats["stars"]) * 2.0
        + math.log1p(stats["issues"]) * 1.0
        + math.log1p(stats["contributed_to"]) * 1.4
        + math.log1p(stats["followers"]) * 0.8
    )
    # Typical active senior profile lands around 40-58
    progress = max(0.25, min(0.96, score / 60.0))
    if progress >= 0.85:
        grade = "S"
    elif progress >= 0.75:
        grade = "A+"
    elif progress >= 0.65:
        grade = "A"
    elif progress >= 0.55:
        grade = "B+"
    else:
        grade = "B"
    return grade, progress


def fmt_num(value: int) -> str:
    return f"{value:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    grade, progress = compute_rank(stats)
    radius = 42
    circumference = 2 * math.pi * radius
    dash_offset = circumference * (1.0 - progress)

    # 16x16 Octicon-style paths
    rows = [
        (
            "Total Stars Earned:",
            fmt_num(stats["stars"]),
            "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
        ),
        (
            "Total Commits (last year):",
            fmt_num(stats["commits"]),
            "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
        ),
        (
            "Total PRs:",
            fmt_num(stats["prs"]),
            "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z",
        ),
        (
            "Total Issues:",
            fmt_num(stats["issues"]),
            "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
        ),
        (
            "Contributed to:",
            fmt_num(stats["contributed_to"]),
            "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
        ),
    ]

    row_svg = []
    for idx, (label, val, path_d) in enumerate(rows):
        y = 69 + idx * 26
        row_svg.append(
            f'  <g transform="translate(25, {y - 12})">\n'
            f'    <svg width="15" height="15" viewBox="0 0 16 16" fill="{t["icon"]}"><path d="{path_d}"/></svg>\n'
            f'    <text x="24" y="12" class="label">{escape(label)}</text>\n'
            f'    <text x="295" y="12" text-anchor="end" class="value">{escape(val)}</text>\n'
            f"  </g>"
        )

    title_text = escape(f"{stats['display_name']}'s GitHub Stats")
    rows_joined = "\n".join(row_svg)

    return f"""<svg width="495" height="195" viewBox="0 0 495 195" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">
  <title id="stats-title">{title_text}</title>
  <style>
    .title {{ font: 600 17px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["title"]}; }}
    .label {{ font: 600 13.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .value {{ font: 700 13.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .grade {{ font: 800 28px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="494" height="194" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>
  <text x="25" y="36" class="title">{title_text}</text>
{rows_joined}
  <g transform="translate(410, 108)">
    <circle cx="0" cy="0" r="{radius}" stroke="{t["ring_bg"]}" stroke-width="6" fill="none"/>
    <circle cx="0" cy="0" r="{radius}" stroke="{t["ring_fg"]}" stroke-width="6" fill="none" stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}" transform="rotate(-90)"/>
    <text x="0" y="10" text-anchor="middle" class="grade">{escape(grade)}</text>
  </g>
</svg>
"""


def render_top_langs_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    langs = stats["languages"]
    bar_width = 445.0

    bar_rects = []
    x_offset = 25.0
    for lang in langs:
        seg_w = (lang["pct"] / 100.0) * bar_width
        bar_rects.append(
            f'    <rect x="{x_offset:.2f}" y="52" width="{seg_w:.2f}" height="9" fill="{escape(lang["color"])}"/>'
        )
        x_offset += seg_w

    legend_items = []
    for idx, lang in enumerate(langs):
        col = idx % 2
        row = idx // 2
        cx = 31 + col * 228
        cy = 84 + row * 22
        text = escape(f"{lang['name']} {lang['pct']:.1f}%")
        legend_items.append(
            f'  <circle cx="{cx}" cy="{cy - 4}" r="5" fill="{escape(lang["color"])}"/>\n'
            f'  <text x="{cx + 12}" y="{cy}" class="lang">{text}</text>'
        )

    bar_joined = "\n".join(bar_rects)
    legend_joined = "\n".join(legend_items)

    return f"""<svg width="495" height="170" viewBox="0 0 495 170" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="langs-title">
  <title id="langs-title">Most Used Languages</title>
  <style>
    .title {{ font: 600 17px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["title"]}; }}
    .lang {{ font: 500 13px -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="25" y="52" width="445" height="9" rx="4.5"/>
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="494" height="169" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>
  <text x="25" y="34" class="title">Most Used Languages</text>
  <g clip-path="url(#bar-clip)">
{bar_joined}
  </g>
{legend_joined}
</svg>
"""


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stats = fetch_profile_data(USERNAME)

    outputs = {
        "github-stats-dark.svg": render_stats_svg(stats, "dark"),
        "github-stats.svg": render_stats_svg(stats, "light"),
        "top-langs-dark.svg": render_top_langs_svg(stats, "dark"),
        "top-langs.svg": render_top_langs_svg(stats, "light"),
    }

    for filename, svg in outputs.items():
        path = OUT_DIR / filename
        path.write_text(svg, encoding="utf-8")
        print(f"Wrote {path} ({len(svg)} bytes)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
