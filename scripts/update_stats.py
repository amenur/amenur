#!/usr/bin/env python3
"""Audit GitHub repositories for zero-rollback merged PRs and generate terminal-style SVG cards + JSON stats.

Zero external dependencies (Python 3 stdlib only).
Writes ONLY sanitized aggregates (counts and repo names/aliases) — never private commits or URLs.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

API_GRAPHQL = "https://api.github.com/graphql"
API_REST = "https://api.github.com"

DB_ROLLBACK_FALSE_POSITIVE_RE = re.compile(r"\w+\.rollback\s*\(", re.IGNORECASE)

REPOS_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(first: 100, after: $cursor, ownerAffiliations: [OWNER]) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        isPrivate
        isFork
        isArchived
        defaultBranchRef { name }
        primaryLanguage { name }
        pushedAt
        pullRequests(states: [MERGED]) { totalCount }
      }
    }
  }
}
"""

REPO_PRS_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 100, after: $cursor, states: [MERGED]) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        title
        headRefName
        mergedAt
        labels(first: 20) { nodes { name } }
      }
    }
  }
}
"""

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0d1117",
        "chrome": "#161b22",
        "card": "#161b22",
        "border": "#30363d",
        "fg": "#e6edf3",
        "muted": "#8b949e",
        "track": "#21262d",
        "key": "#ffa657",
        "val": "#a5d6ff",
        "ascii": "#58a6ff",
        "bar_priv": "#58a6ff",
        "bar_pub": "#3fb950",
        "accent_green": "#39d353",
        "pill_bg": "#21262d",
        "pill_pub_bg": "#12261e",
        "pill_pub_fg": "#3fb950",
        "bar_text": "#0d1117",
        "cell_0": "#161b22",
        "cell_1": "#0e4429",
        "cell_2": "#006d32",
        "cell_3": "#26a641",
        "cell_4": "#39d353",
        "cell_fg_low": "#e6edf3",
        "cell_fg_high": "#0d1117",
    },
    "light": {
        "bg": "#ffffff",
        "chrome": "#f6f8fa",
        "card": "#f6f8fa",
        "border": "#d0d7de",
        "fg": "#1f2328",
        "muted": "#59636e",
        "track": "#eaeef2",
        "key": "#bc4c00",
        "val": "#0969da",
        "ascii": "#0969da",
        "bar_priv": "#0969da",
        "bar_pub": "#1a7f37",
        "accent_green": "#1a7f37",
        "pill_bg": "#eaeef2",
        "pill_pub_bg": "#dafbe1",
        "pill_pub_fg": "#1a7f37",
        "bar_text": "#ffffff",
        "cell_0": "#ebedf0",
        "cell_1": "#9be9a8",
        "cell_2": "#40c463",
        "cell_3": "#30a14e",
        "cell_4": "#216e39",
        "cell_fg_low": "#1f2328",
        "cell_fg_high": "#ffffff",
    },
}

STRINGS: dict[str, str] = {
    "title": "Zero-Rollback PR Delivery",
    "updated": "audited",
    "kpi_prs_label": "ZERO-ROLLBACK PRS",
    "kpi_prs_sub": "of {total} merged PRs ({rate}%)",
    "kpi_repos_label": "CLEAN PROJECTS",
    "kpi_repos_sub": "repos with 0 rollbacks",
    "kpi_top_label": "TOP CLEAN PROJECT",
    "kpi_top_sub": "{count} PRs · 0 rollbacks",
    "section": "Top projects by merged PRs with zero rollbacks",
    "legend_priv": "Private (0 rollbacks)",
    "legend_pub": "Public (0 rollbacks)",
    "tag_priv": "private",
    "tag_pub": "public",
    "prs_suffix": "PRs · 0 rb",
    "footer": "Auto-audited daily via GitHub API · Excludes any repo with revert/rollback PRs or commits on default branch",
    "badge_label": "zero-rollback PRs",
    "badge_msg": "{clean} ({rate}%) · {repos} clean repos",
}

ASCII_ART = [
    "  ╔═╗ ╔═╗",
    "  ╚═╗ ╠╣ ",
    "  ╚═╝ ╚  ",
]


def resolve_token() -> str:
    """Resolve GitHub API token from environment or local gh CLI."""
    for env_var in ("GH_STATS_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True, stderr=subprocess.DEVNULL)
        token = out.strip()
        if token:
            return token
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass
    raise RuntimeError("No GitHub token found. Set GH_STATS_TOKEN / GITHUB_TOKEN or login with gh.")


def api_request(url: str, token: str, payload: dict[str, Any] | None = None) -> tuple[Any, dict[str, str]]:
    """Perform an authenticated GitHub API request and return (json_body, headers)."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "amenur-zero-rollback-stats",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="POST" if data is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return json.loads(resp.read().decode("utf-8")), headers
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API {exc.code} for {url}: {body[:300]}") from exc


def graphql(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    """Execute a GitHub GraphQL query."""
    res, _ = api_request(API_GRAPHQL, token, {"query": query, "variables": variables})
    if res.get("errors"):
        raise RuntimeError(f"GraphQL errors: {res['errors']}")
    return res["data"]


def fetch_owned_repos(owner: str, token: str) -> list[dict[str, Any]]:
    """List all repositories owned by `owner` using GraphQL pagination."""
    repos: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        data = graphql(REPOS_QUERY, {"login": owner, "cursor": cursor}, token)
        conn = data["user"]["repositories"]
        repos.extend(conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            break
        cursor = conn["pageInfo"]["endCursor"]
    return repos


def fetch_merged_prs(owner: str, repo: str, token: str) -> list[dict[str, Any]]:
    """Fetch all merged PRs for a single repository."""
    prs: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        data = graphql(REPO_PRS_QUERY, {"owner": owner, "name": repo, "cursor": cursor}, token)
        conn = data["repository"]["pullRequests"]
        prs.extend(conn["nodes"])
        if not conn["pageInfo"]["hasNextPage"]:
            break
        cursor = conn["pageInfo"]["endCursor"]
    return prs


def parse_next_link(link_header: str) -> str | None:
    """Extract rel='next' URL from a GitHub REST Link header."""
    for part in link_header.split(","):
        match = re.search(r'<([^>]+)>;\s*rel="next"', part)
        if match:
            return match.group(1)
    return None


def fetch_default_branch_commits(owner: str, repo: str, token: str, since: str | None = None) -> list[tuple[str, str]]:
    """Fetch (date_yyyy_mm_dd, subject) for commits on the default branch."""
    items: list[tuple[str, str]] = []
    qs = "per_page=100"
    if since:
        qs += f"&since={urllib.parse.quote(since)}"
    url: str | None = f"{API_REST}/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/commits?{qs}"
    while url:
        batch, headers = api_request(url, token)
        for item in batch:
            commit = item.get("commit") or {}
            msg = commit.get("message") or ""
            first_line = msg.splitlines()[0] if msg else ""
            date_str = ((commit.get("author") or {}).get("date") or "")[:10]
            items.append((date_str, first_line))
        url = parse_next_link(headers.get("link", ""))
    return items


def build_activity_window(daily_counts: Counter[str], today: datetime, days: int = 30) -> dict[str, Any]:
    """Compute a 30-day daily commit series, current streak, and peak."""
    series: list[dict[str, Any]] = []
    for offset in range(days - 1, -1, -1):
        day = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
        series.append({"date": day, "count": int(daily_counts.get(day, 0))})

    total = sum(d["count"] for d in series)
    active_days = sum(1 for d in series if d["count"] > 0)
    peak = max(series, key=lambda d: d["count"]) if series else {"date": "", "count": 0}

    # Current streak ending today (or yesterday if today is still 0)
    streak = 0
    end_idx = len(series) - 1
    if end_idx >= 0 and series[end_idx]["count"] == 0:
        end_idx -= 1
    while end_idx >= 0 and series[end_idx]["count"] > 0:
        streak += 1
        end_idx -= 1

    return {
        "window_days": days,
        "total_commits": total,
        "active_days": active_days,
        "current_streak_days": streak,
        "peak_date": peak["date"],
        "peak_commits": peak["count"],
        "days": series,
    }


def is_rollback_pr(pr: dict[str, Any], pr_regexes: list[re.Pattern[str]], rollback_labels: set[str]) -> bool:
    """Return True if a PR represents a revert or rollback."""
    title = pr.get("title") or ""
    branch = pr.get("headRefName") or ""
    labels = {
        (lbl.get("name") or "").strip().lower()
        for lbl in ((pr.get("labels") or {}).get("nodes") or [])
    }
    if labels & rollback_labels:
        return True
    cleaned_title = DB_ROLLBACK_FALSE_POSITIVE_RE.sub("", title)
    return any(rx.search(cleaned_title) or rx.search(branch) for rx in pr_regexes)


def is_rollback_commit(subject: str, commit_regexes: list[re.Pattern[str]]) -> bool:
    """Return True if a commit subject line indicates a revert or rollback."""
    cleaned = DB_ROLLBACK_FALSE_POSITIVE_RE.sub("", subject.strip())
    return any(rx.search(cleaned) for rx in commit_regexes)


def should_include_repo(repo: dict[str, Any], cfg: dict[str, Any]) -> bool:
    """Check whether a repository passes config filters."""
    if repo["name"] in set(cfg.get("exclude_repos", [])):
        return False
    if repo["isPrivate"] and not cfg.get("include_private", True):
        return False
    if repo["isFork"] and not cfg.get("include_forks", False):
        return False
    if repo["isArchived"] and not cfg.get("include_archived", False):
        return False
    merged_count = (repo.get("pullRequests") or {}).get("totalCount", 0)
    return merged_count >= int(cfg.get("min_merged_prs", 1))


def collect_stats(cfg: dict[str, Any], token: str) -> dict[str, Any]:
    """Audit all eligible repositories and return sanitized stats dictionary."""
    owner = cfg["owner"]
    pr_regexes = [re.compile(p, re.IGNORECASE) for p in cfg["rollback_pr_patterns"]]
    commit_regexes = [re.compile(p, re.IGNORECASE) for p in cfg["rollback_commit_patterns"]]
    rollback_labels = {lbl.lower() for lbl in cfg.get("rollback_labels", [])}
    aliases: dict[str, str] = cfg.get("aliases", {})

    now = datetime.now(timezone.utc)
    since_365d = (now - timedelta(days=372)).strftime("%Y-%m-%dT%H:%M:%SZ")
    repos = fetch_owned_repos(owner, token)
    audited: list[dict[str, Any]] = []
    daily_commits: Counter[str] = Counter()

    for repo in repos:
        if repo["isFork"] and not cfg.get("include_forks", False):
            continue
        name = repo["name"]
        include_pr_audit = should_include_repo(repo, cfg)
        pushed_recent = (repo.get("pushedAt") or "") >= since_365d

        if include_pr_audit:
            prs = fetch_merged_prs(owner, name, token)
            pr_rb = sum(1 for pr in prs if is_rollback_pr(pr, pr_regexes, rollback_labels))
            commits = fetch_default_branch_commits(owner, name, token)
            commit_rb = sum(1 for _, subj in commits if is_rollback_commit(subj, commit_regexes))
            rollbacks = max(pr_rb, commit_rb)
            for day, _ in commits:
                if day:
                    daily_commits[day] += 1

            audited.append(
                {
                    "name": aliases.get(name, name),
                    "is_private": bool(repo["isPrivate"]),
                    "merged_prs": len(prs),
                    "rollbacks": rollbacks,
                    "zero_rollback": rollbacks == 0,
                }
            )
        elif pushed_recent and (not repo["isPrivate"] or cfg.get("include_private", True)):
            commits = fetch_default_branch_commits(owner, name, token, since=since_365d)
            for day, _ in commits:
                if day:
                    daily_commits[day] += 1

    activity_365d = build_activity_window(daily_commits, now, days=371)
    return summarize_stats(owner, audited, activity_365d=activity_365d)


def summarize_stats(
    owner: str,
    audited: list[dict[str, Any]],
    activity_365d: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute aggregate counters and sorted zero-rollback ranking."""
    clean_repos = sorted(
        [r for r in audited if r["zero_rollback"]],
        key=lambda r: (-r["merged_prs"], r["name"].lower()),
    )
    excluded_count = sum(1 for r in audited if not r["zero_rollback"])
    total_merged = sum(r["merged_prs"] for r in audited)
    clean_merged = sum(r["merged_prs"] for r in clean_repos)
    clean_rate = round((clean_merged / total_merged * 100.0), 1) if total_merged else 100.0

    summary: dict[str, Any] = {
        "owner": owner,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "totals": {
            "total_merged_prs": total_merged,
            "zero_rollback_merged_prs": clean_merged,
            "clean_pr_rate_pct": clean_rate,
            "audited_repos": len(audited),
            "clean_repos": len(clean_repos),
            "repos_with_rollbacks": excluded_count,
        },
        "zero_rollback_ranking": clean_repos,
    }
    if activity_365d is not None:
        summary["activity_365d"] = activity_365d
    return summary


def truncate_label(text: str, max_len: int = 22) -> str:
    """Truncate long repository names cleanly."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def render_window_chrome(width: int, title: str, right_text: str, t: dict[str, str]) -> str:
    """Render macOS/Linux terminal top bar for cohesive SVG cards."""
    return f"""  <path d="M 1 12 Q 1 1 12 1 L {width - 12} 1 Q {width - 1} 1 {width - 1} 12 L {width - 1} 34 L 1 34 Z" fill="{t['chrome']}"/>
  <line x1="1" y1="34" x2="{width - 1}" y2="34" stroke="{t['border']}"/>
  <circle cx="20" cy="17.5" r="5" fill="#ff5f56"/>
  <circle cx="38" cy="17.5" r="5" fill="#ffbd2e"/>
  <circle cx="56" cy="17.5" r="5" fill="#27c93f"/>
  <text x="{width // 2}" y="21.5" text-anchor="middle" font-size="11.5" font-weight="600" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['muted']}">{html.escape(title)}</text>
  <text x="{width - 20}" y="21.5" text-anchor="end" font-size="11" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['muted']}">{html.escape(right_text)}</text>"""


def render_hero_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Render a terminal neofetch-style hero SVG card with live zero-rollback streak."""
    t = THEMES[theme_name]
    totals = stats["totals"]
    rate_str = f"{totals['clean_pr_rate_pct']:.1f}"
    height = 266

    ascii_svg = []
    for i, line in enumerate(ASCII_ART):
        y = 122 + i * 19
        ascii_svg.append(
            f'<text x="44" y="{y}" font-size="14" font-weight="700" xml:space="preserve" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
            f'fill="{t["ascii"]}">{html.escape(line)}</text>'
        )

    rows = [
        ("role", "Engineer · builder of things that work", t["val"]),
        ("vibe", "keep main boring (allergic to rollbacks)", t["val"]),
        ("stack", "Python · Rust · TypeScript · Terraform · Docker", t["val"]),
        ("rules", "cyclomatic <= 10 · no-bypass CI · GlitchTip loop", t["val"]),
        ("oss", "AIL_Helper — local LLM hardware estimator in Rust", t["val"]),
        (
            "streak",
            f"{totals['zero_rollback_merged_prs']} merged PRs · 0 rollbacks across {totals['clean_repos']} repos ({rate_str}%)",
            t["accent_green"],
        ),
    ]
    kv_svg = []
    for i, (key, val, val_color) in enumerate(rows):
        y = 104 + i * 21
        dots = "." * max(2, 9 - len(key))
        kv_svg.append(
            f'<text x="248" y="{y}" font-size="12.5" xml:space="preserve" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace">'
            f'<tspan fill="{t["key"]}" font-weight="700">{html.escape(key)}</tspan>'
            f'<tspan fill="{t["muted"]}"> {dots} </tspan>'
            f'<tspan fill="{val_color}" font-weight="600">{html.escape(val)}</tspan></text>'
        )

    chrome = render_window_chrome(820, "amenur@factory: ~", f"synced {stats['generated_at']}", t)
    ascii_block = "\n  ".join(ascii_svg)
    kv_block = "\n  ".join(kv_svg)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{height}" viewBox="0 0 820 {height}" role="img" aria-label="amenur terminal profile">
  <rect x="0.5" y="0.5" width="819" height="{height - 1}" rx="12" fill="{t['bg']}" stroke="{t['border']}"/>
{chrome}

  <!-- Left ASCII emblem card -->
  <rect x="24" y="54" width="196" height="164" rx="8" fill="{t['card']}" stroke="{t['border']}"/>
  <text x="40" y="80" font-size="12.5" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"><tspan fill="{t['accent_green']}">&gt;_</tspan><tspan fill="{t['fg']}"> amenur</tspan></text>
  <line x1="40" y1="92" x2="204" y2="92" stroke="{t['border']}" stroke-dasharray="3 3"/>
  {ascii_block}
  <text x="148" y="138" font-size="11.5" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['accent_green']}">0 rb</text>
  <text x="148" y="155" font-size="11.5" font-weight="600" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['muted']}">only</text>
  <line x1="40" y1="184" x2="204" y2="184" stroke="{t['border']}" stroke-dasharray="3 3"/>
  <text x="40" y="204" font-size="11.5" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"><tspan fill="{t['muted']}">gate.py: </tspan><tspan fill="{t['accent_green']}" font-weight="700">PASS</tspan></text>

  <!-- Right Neofetch block -->
  <text x="248" y="70" font-size="13.5" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"><tspan fill="{t['accent_green']}">amenur</tspan><tspan fill="{t['muted']}">@</tspan><tspan fill="{t['ascii']}">github</tspan></text>
  <line x1="248" y1="81" x2="796" y2="81" stroke="{t['border']}" stroke-dasharray="3 3"/>
  {kv_block}

  <!-- Bottom prompt -->
  <line x1="24" y1="234" x2="796" y2="234" stroke="{t['border']}" stroke-dasharray="3 3"/>
  <text x="24" y="253" font-size="12" xml:space="preserve" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"><tspan fill="{t['accent_green']}" font-weight="700">amenur@factory</tspan><tspan fill="{t['muted']}">:~$ </tspan><tspan fill="{t['fg']}">./gate.py --audit-rollbacks</tspan><tspan fill="{t['muted']}">  →  </tspan><tspan fill="{t['accent_green']}" font-weight="700">PASS</tspan><tspan fill="{t['muted']}"> ({totals['clean_repos']}/{totals['audited_repos']} repos spotless)</tspan></text>
</svg>
"""


def render_svg_rows(
    ranking: list[dict[str, Any]],
    theme: dict[str, str],
    labels: dict[str, str],
    start_y: int,
    row_h: int,
) -> list[str]:
    """Build SVG elements for ranked repository bars."""
    max_prs = max((r["merged_prs"] for r in ranking), default=1)
    bar_x = 258
    bar_max_w = 424
    parts: list[str] = []

    for idx, repo in enumerate(ranking):
        y = start_y + idx * row_h
        is_priv = repo["is_private"]
        name_esc = html.escape(truncate_label(repo["name"], 22))
        tag_text = labels["tag_priv"] if is_priv else labels["tag_pub"]
        tag_bg = theme["pill_bg"] if is_priv else theme["pill_pub_bg"]
        tag_fg = theme["muted"] if is_priv else theme["pill_pub_fg"]
        bar_color = theme["bar_priv"] if is_priv else theme["bar_pub"]
        bar_w = max(14, round(bar_max_w * (repo["merged_prs"] / max_prs)))
        prs_val = repo["merged_prs"]

        parts.append(
            f'<text x="24" y="{y + 15}" font-size="12.5" font-weight="600" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
            f'fill="{theme["fg"]}">{name_esc}</text>'
        )
        parts.append(
            f'<rect x="196" y="{y + 2}" width="52" height="17" rx="8.5" fill="{tag_bg}"/>'
            f'<text x="222" y="{y + 13.5}" text-anchor="middle" font-size="9.5" font-weight="600" '
            f'fill="{tag_fg}">{html.escape(tag_text)}</text>'
        )
        parts.append(
            f'<rect x="{bar_x}" y="{y + 1}" width="{bar_max_w}" height="19" rx="5" fill="{theme["track"]}"/>'
            f'<rect x="{bar_x}" y="{y + 1}" width="{bar_w}" height="19" rx="5" fill="{bar_color}"/>'
        )
        if bar_w >= 34:
            parts.append(
                f'<text x="{bar_x + 8}" y="{y + 14.5}" font-size="11" font-weight="700" '
                f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
                f'fill="{theme["bar_text"]}">{prs_val}</text>'
            )
        parts.append(
            f'<text x="796" y="{y + 15}" text-anchor="end" font-size="12" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
            f'fill="{theme["fg"]}">{prs_val} <tspan fill="{theme["muted"]}" font-size="11">'
            f'{html.escape(labels["prs_suffix"])}</tspan></text>'
        )
    return parts


def render_svg(stats: dict[str, Any], theme_name: str, max_repos: int) -> str:
    """Render a terminal-styled zero-rollback PR leaderboard SVG card."""
    t = THEMES[theme_name]
    s = STRINGS
    totals = stats["totals"]
    ranking = stats["zero_rollback_ranking"][:max_repos]
    top_repo = ranking[0] if ranking else {"name": "—", "merged_prs": 0}

    row_h = 30
    rows_start_y = 216
    rows_height = max(1, len(ranking)) * row_h
    total_h = rows_start_y + rows_height + 44
    rate_str = f"{totals['clean_pr_rate_pct']:.1f}"

    kpi_prs_sub = s["kpi_prs_sub"].format(total=totals["total_merged_prs"], rate=rate_str)
    kpi_top_sub = s["kpi_top_sub"].format(count=top_repo["merged_prs"])
    rows_svg = "\n  ".join(render_svg_rows(ranking, t, s, rows_start_y, row_h))
    chrome = render_window_chrome(
        820, "amenur@factory: ~/zero-rollback-leaderboard", f"{s['updated']} {stats['generated_at']}", t
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="{total_h}" viewBox="0 0 820 {total_h}" role="img" aria-label="{html.escape(s['title'])}">
  <rect x="0.5" y="0.5" width="819" height="{total_h - 1}" rx="12" fill="{t['bg']}" stroke="{t['border']}"/>
{chrome}

  <!-- KPI Cards -->
  <rect x="24" y="52" width="246" height="86" rx="8" fill="{t['card']}" stroke="{t['border']}"/>
  <text x="38" y="74" font-size="10.5" font-weight="600" letter-spacing="0.6" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['kpi_prs_label'])}</text>
  <text x="38" y="106" font-size="28" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['accent_green']}">{totals['zero_rollback_merged_prs']}</text>
  <text x="38" y="126" font-size="11.5" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(kpi_prs_sub)}</text>

  <rect x="286" y="52" width="248" height="86" rx="8" fill="{t['card']}" stroke="{t['border']}"/>
  <text x="300" y="74" font-size="10.5" font-weight="600" letter-spacing="0.6" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['kpi_repos_label'])}</text>
  <text x="300" y="106" font-size="28" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['fg']}">{totals['clean_repos']} / {totals['audited_repos']}</text>
  <text x="300" y="126" font-size="11.5" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['kpi_repos_sub'])}</text>

  <rect x="550" y="52" width="246" height="86" rx="8" fill="{t['card']}" stroke="{t['border']}"/>
  <text x="564" y="74" font-size="10.5" font-weight="600" letter-spacing="0.6" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['kpi_top_label'])}</text>
  <text x="564" y="106" font-size="24" font-weight="700" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['fg']}">{html.escape(truncate_label(top_repo['name'], 14))}</text>
  <text x="564" y="126" font-size="11.5" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(kpi_top_sub)}</text>

  <!-- Section header & legend -->
  <text x="24" y="172" font-size="13" font-weight="600" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['fg']}">{html.escape(s['section'])}</text>
  <rect x="24" y="186" width="10" height="10" rx="2.5" fill="{t['bar_priv']}"/>
  <text x="40" y="195" font-size="11" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['legend_priv'])}</text>
  <rect x="176" y="186" width="10" height="10" rx="2.5" fill="{t['bar_pub']}"/>
  <text x="192" y="195" font-size="11" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['legend_pub'])}</text>

  <!-- Ranked rows -->
  {rows_svg}

  <!-- Footer -->
  <line x1="24" y1="{total_h - 32}" x2="796" y2="{total_h - 32}" stroke="{t['border']}" stroke-dasharray="3 3"/>
  <text x="24" y="{total_h - 14}" font-size="10.5" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">{html.escape(s['footer'])}</text>
</svg>
"""


def intensity_level(count: int, peak: int) -> int:
    """Map a daily commit count to GitHub heatmap level 0..4."""
    if count <= 0:
        return 0
    if peak <= 4:
        return min(4, count)
    ratio = count / max(1, peak)
    if ratio <= 0.15:
        return 1
    if ratio <= 0.35:
        return 2
    if ratio <= 0.65:
        return 3
    return 4


def render_activity_svg(stats: dict[str, Any], theme_name: str) -> str:
    """Render a 53x7 GitHub contribution matrix SVG (steipete/gitlyy style) with per-day counts."""
    t = THEMES[theme_name]
    act = stats.get("activity_365d") or build_activity_window(Counter(), datetime.now(timezone.utc), days=371)
    counts_by_date = {d["date"]: int(d["count"]) for d in act["days"]}

    end_date = datetime.strptime(stats["generated_at"], "%Y-%m-%d").date()
    # Align grid start to Sunday 52 weeks before the Sunday of end_date's week (53 columns total)
    days_since_sun = (end_date.weekday() + 1) % 7
    current_week_sun = end_date - timedelta(days=days_since_sun)
    start_date = current_week_sun - timedelta(weeks=52)

    cell = 15
    gap = 3
    pitch = cell + gap
    grid_x = 44
    grid_y = 78
    weeks = 53
    width = grid_x + weeks * pitch - gap + 24
    height = grid_y + 7 * pitch - gap + 44

    peak = int(act.get("peak_commits", 0))
    total_commits = int(act.get("total_commits", 0))
    streak = int(act.get("current_streak_days", 0))

    cells_svg: list[str] = []
    months_svg: list[str] = []
    last_month = -1
    last_label_x = -999

    for w in range(weeks):
        col_x = grid_x + w * pitch
        week_start = start_date + timedelta(days=w * 7)
        week_mid = week_start + timedelta(days=3)
        if week_mid.month != last_month:
            if col_x - last_label_x >= 36:
                months_svg.append(
                    f'<text x="{col_x}" y="68" font-size="10.5" '
                    f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" '
                    f'fill="{t["muted"]}">{week_mid.strftime("%b")}</text>'
                )
                last_label_x = col_x
            last_month = week_mid.month

        for dow in range(7):
            day = week_start + timedelta(days=dow)
            if day > end_date:
                continue
            iso = day.strftime("%Y-%m-%d")
            cnt = counts_by_date.get(iso, 0)
            lvl = intensity_level(cnt, peak)
            cy = grid_y + dow * pitch
            fill = t[f"cell_{lvl}"]
            cells_svg.append(
                f'<rect x="{col_x}" y="{cy}" width="{cell}" height="{cell}" rx="3" fill="{fill}">'
                f'<title>{iso}: {cnt}</title></rect>'
            )
            if cnt > 0:
                txt_color = t["cell_fg_high"] if lvl >= 3 else t["cell_fg_low"]
                font_sz = "7.2" if cnt >= 100 else ("8.2" if cnt >= 10 else "9")
                cells_svg.append(
                    f'<text x="{col_x + cell / 2:.1f}" y="{cy + 10.6:.1f}" text-anchor="middle" '
                    f'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
                    f'font-size="{font_sz}" font-weight="700" fill="{txt_color}">{cnt}</text>'
                )

    day_labels = [(1, "Mon"), (3, "Wed"), (5, "Fri")]
    days_svg = [
        f'<text x="14" y="{grid_y + r * pitch + 11}" font-size="10" '
        f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" '
        f'fill="{t["muted"]}">{lbl}</text>'
        for r, lbl in day_labels
    ]

    pill_text = f"{total_commits:,} commits · {streak}d streak"
    pill_w = max(168, len(pill_text) * 7 + 26)
    pill_x = width - 24 - pill_w

    legend_y = height - 22
    legend_x = width - 24 - 168
    legend_svg = [
        f'<text x="{legend_x}" y="{legend_y + 10}" font-size="10.5" '
        f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t["muted"]}">Less</text>'
    ]
    for lvl in range(5):
        lx = legend_x + 32 + lvl * 16
        legend_svg.append(
            f'<rect x="{lx}" y="{legend_y}" width="12" height="12" rx="2.5" fill="{t[f"cell_{lvl}"]}"/>'
        )
    legend_svg.append(
        f'<text x="{legend_x + 116}" y="{legend_y + 10}" font-size="10.5" '
        f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t["muted"]}">More</text>'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="GitHub Contribution Matrix">
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{t['bg']}" stroke="{t['border']}"/>
  <path d="M 1 10 Q 1 1 10 1 L {width - 10} 1 Q {width - 1} 1 {width - 1} 10 L {width - 1} 4 L 1 4 Z" fill="{t['accent_green']}"/>

  <!-- Header -->
  <circle cx="28" cy="29" r="5.5" fill="{t['accent_green']}" opacity="0.22"/>
  <circle cx="28" cy="29" r="2.6" fill="{t['accent_green']}"/>
  <text x="41" y="33.5" font-size="14" font-weight="600" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['ascii']}">Contributions</text>
  <text x="148" y="33" font-size="11.5" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['muted']}">last 52 weeks · updated {html.escape(stats['generated_at'])}</text>

  <rect x="{pill_x}" y="17" width="{pill_w}" height="24" rx="12" fill="{t['accent_green']}" opacity="0.14"/>
  <text x="{pill_x + pill_w / 2:.1f}" y="33" text-anchor="middle" font-size="11.5" font-weight="600" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" fill="{t['accent_green']}">{html.escape(pill_text)}</text>

  <line x1="20" y1="52" x2="{width - 20}" y2="52" stroke="{t['border']}" stroke-width="0.8"/>

  <!-- Month & Day labels -->
  {''.join(months_svg)}
  {''.join(days_svg)}

  <!-- 53x7 Contribution Matrix -->
  {''.join(cells_svg)}

  <!-- Footer & Legend -->
  <text x="{grid_x}" y="{legend_y + 10}" font-size="10.5" font-family="-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif" fill="{t['muted']}">Commits across owned repos (public + private, incl. factory bots) · aggregated daily counts</text>
  {''.join(legend_svg)}
</svg>
"""


def write_outputs(root: Path, stats: dict[str, Any], max_repos: int) -> None:
    """Write stats.json, Shields.io badge JSON, and dark/light hero + leaderboard + activity SVGs."""
    data_dir = root / "data"
    assets_dir = root / "assets"
    data_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    (data_dir / "stats.json").write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    totals = stats["totals"]
    rate_str = f"{totals['clean_pr_rate_pct']:.1f}"
    badge = {
        "schemaVersion": 1,
        "label": STRINGS["badge_label"],
        "message": STRINGS["badge_msg"].format(
            clean=totals["zero_rollback_merged_prs"],
            rate=rate_str,
            repos=totals["clean_repos"],
        ),
        "color": "2ea043",
    }
    (data_dir / "badge.json").write_text(
        json.dumps(badge, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for theme in ("dark", "light"):
        (assets_dir / f"hero-{theme}.svg").write_text(render_hero_svg(stats, theme), encoding="utf-8")
        (assets_dir / f"zero-rollback-{theme}.svg").write_text(
            render_svg(stats, theme, max_repos), encoding="utf-8"
        )
        (assets_dir / f"activity-{theme}.svg").write_text(
            render_activity_svg(stats, theme), encoding="utf-8"
        )

    update_readme_cache_bust(root, stats["generated_at"])


def update_readme_cache_bust(root: Path, stamp: str) -> None:
    """Refresh ?v=... cache-buster on auto-generated SVG URLs in README.md if present."""
    readme = root / "README.md"
    if not readme.exists():
        return
    original = readme.read_text(encoding="utf-8")
    updated = re.sub(
        r"(assets/(?:hero|zero-rollback|activity)-(?:dark|light)\.svg)\?v=[0-9A-Za-z_-]+",
        rf"\1?v={stamp}",
        original,
    )
    if updated != original:
        readme.write_text(updated, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate zero-rollback GitHub PR stats and SVG cards.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--from-json", type=Path, default=None, help="Re-render SVGs from an existing stats.json")
    args = parser.parse_args(argv)

    cfg_path = args.config or (args.root / "config.json")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    if args.from_json:
        stats = json.loads(args.from_json.read_text(encoding="utf-8"))
    else:
        token = resolve_token()
        stats = collect_stats(cfg, token)

    write_outputs(args.root, stats, int(cfg.get("max_repos_in_card", 7)))
    print(
        f"Generated stats for {stats['owner']}: "
        f"{stats['totals']['zero_rollback_merged_prs']}/{stats['totals']['total_merged_prs']} zero-rollback PRs "
        f"across {stats['totals']['clean_repos']}/{stats['totals']['audited_repos']} clean repos."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
