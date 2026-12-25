"""Creator outlier pipeline: the same steps as the two Make.com scenarios, runnable locally.

  scan    1. pull recent Reels for each creator on the list (Apify)
          2. score each video against that creator's normal (outliers.py)
          3. write the daily outlier report + board rows (Airtable "Ideas" table format)
  script  4. for each idea the coach approved: find PubMed studies (research.py)
          5. write hooks, visual hook, script, caption, CTA in the coach's voice (writer.py)
          6. check every health claim cites a returned study; flag the rest for review

Usage (offline sample data, no keys needed):
  python pipeline.py scan   --offline ../samples/apify --today 2026-12-25 --out ../samples
  python pipeline.py script --ideas ../samples/ideas.json --approve ../samples/approved.txt \\
                            --research ../samples/pubmed/research.json --mock-ai ../samples/mock-ai --out ../samples
Live (each needs its own key): APIFY_TOKEN for scan, ANTHROPIC_API_KEY for script,
and leave out --research to query PubMed live.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import outliers
import research
import writer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
APIFY_ACTOR = "apify~instagram-reel-scraper"

BOARD_COLUMNS = [
    "Idea", "Stage", "Creator", "Platform", "Video URL", "Posted", "Views", "Creator normal (median)",
    "Outlier score", "Engagement rate", "Caption", "Transcript",
    "Hook 1", "Hook 2", "Hook 3", "Visual hook", "Script", "Post caption", "CTA", "Sources", "Script check",
]


# ---------- config ----------
def load_settings(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8")) if path and Path(path).exists() else {}


def load_creators(path: Path) -> list[dict]:
    """Active creators from the creators sheet. "@name" and "name" are the same creator,
    and active accepts TRUE, yes, y or 1 in any case (an empty cell counts as active)."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")  # -sig: Excel adds a BOM
    except UnicodeDecodeError:
        text = Path(path).read_text(encoding="cp1252")  # re-saved from Excel on Windows
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    out = []
    for r in rows:
        name = (r.get("username") or "").strip().lstrip("@").strip()
        active = str(r.get("active") or "TRUE").strip().lower()
        if name and active in ("true", "yes", "y", "1"):
            out.append({**r, "username": name})
    return out


# ---------- step 1: pull videos ----------
def fetch_apify(usernames: list[str], per_creator: int, token: str) -> list[dict]:
    """Run Apify's Instagram Reel Scraper and return its dataset rows (not run against a live account yet)."""
    # The token goes in a header, not the URL, so it can't end up in proxy logs or error messages.
    url = f"https://api.apify.com/v2/acts/{APIFY_ACTOR}/run-sync-get-dataset-items"
    body = json.dumps({"username": usernames, "resultsLimit": per_creator}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            rows = json.load(r)
    except urllib.error.HTTPError as e:
        hint = " (check APIFY_TOKEN)" if e.code in (401, 403) else ""
        raise ApifyError(f"Apify returned HTTP {e.code}{hint}") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise ApifyError(f"could not reach Apify: {e}") from None
    except json.JSONDecodeError:
        raise ApifyError("Apify sent a reply that is not JSON") from None
    if not isinstance(rows, list):
        raise ApifyError("Apify's reply was not a list of rows")
    return rows


class ApifyError(RuntimeError):
    """The scrape failed; the message says why, without the token."""


def load_offline(folder: Path) -> list[dict]:
    rows = []
    for p in sorted(Path(folder).glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        rows.extend(data if isinstance(data, list) else data.get("items", []))
    return rows


# ---------- step 2-3: score + report ----------
def scan(rows: list[dict], now: datetime, settings: dict, creators: list[str] | None = None):
    videos, unusable = [], 0
    for row in rows:
        v = outliers.video_from_apify(row)
        if v is None:
            unusable += 1
        else:
            videos.append(v)
    grouped = outliers.group_by_creator(videos)
    names = [c.lower() for c in creators] if creators else sorted(grouped)
    results = []
    for name in names:
        vids = grouped.get(name, [])
        if not vids:
            results.append(outliers.CreatorResult(creator=name, skipped_reason="no videos returned"))
        else:
            results.append(outliers.score_creator(vids, now, settings))
    return results, unusable


def idea_rows(results) -> list[dict]:
    rows = []
    for res in results:
        for s in res.outliers:
            v = s.video
            rows.append(
                {
                    "Idea": f"@{v.creator}: {v.caption[:60]}",
                    "Stage": "Idea",
                    "Creator": v.creator,
                    "Platform": v.platform,
                    "Video URL": v.url,
                    "Posted": v.posted.date().isoformat(),
                    "Views": v.views,
                    "Creator normal (median)": int(s.baseline),
                    "Outlier score": round(s.score, 1),
                    "Engagement rate": f"{v.engagement_rate:.1%}",
                    "Caption": v.caption,
                    "Transcript": v.transcript,
                    "short_code": v.short_code,
                }
            )
    rows.sort(key=lambda r: r["Outlier score"], reverse=True)
    return rows


def report_md(results, ideas, now: datetime, threshold: float, unusable: int) -> str:
    lines = [f"# Outlier report, {now.date().isoformat()}", ""]
    lines.append(f"{len(ideas)} new outliers (at least {threshold:g}x the creator's normal views).")
    if unusable:
        lines.append(f"{unusable} scraped rows had no views, date or link and were skipped.")
    lines += ["", "| Score | Creator | Views | Normal | Engagement | Video |", "|---|---|---|---|---|---|"]
    for r in ideas:
        lines.append(
            f"| {r['Outlier score']}x | @{r['Creator']} | {r['Views']:,} | {r['Creator normal (median)']:,} "
            f"| {r['Engagement rate']} | {_md_link(r['Caption'][:50], r['Video URL'])} |"
        )
    lines += ["", "## By creator", ""]
    for res in results:
        if res.skipped_reason:
            lines.append(f"- @{res.creator}: skipped, {res.skipped_reason}")
        else:
            top = res.scored[0]
            lines.append(
                f"- @{res.creator}: {len(res.scored)} videos scored, normal {int(res.normal):,} views, "
                f"{len(res.outliers)} outlier(s), best {top.score:.1f}x"
                + (f", {res.too_new} too new to score yet" if res.too_new else "")
            )
    return "\n".join(lines) + "\n"


def _md_link(text: str, url: str) -> str:
    """A link that stays in one table cell. Captions often have line breaks, "|" and brackets,
    which would end the row, add a column or end the link text early."""
    label = re.sub(r"([\\|\[\]])", r"\\\1", " ".join(text.split())) or "video"
    href = url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    return f"[{label}]({href})"


def write_board_csv(rows: list[dict], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=BOARD_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in BOARD_COLUMNS})


# ---------- step 4-6: scripts ----------
def script_ideas(ideas: list[dict], approved: set[str], voice: str, research_data, mock_dir) -> list[dict]:
    out = []
    for idea in ideas:
        if idea["short_code"] not in approved:
            out.append(idea)
            continue
        item = {
            "creator": idea["Creator"], "platform": idea["Platform"], "views": idea["Views"],
            "score": idea["Outlier score"], "caption": idea["Caption"], "transcript": idea["Transcript"],
            "short_code": idea["short_code"],
        }
        try:
            if research_data is not None:
                studies = research_data.get(idea["short_code"], [])
            else:
                studies = research.search_pubmed(idea.get("research_query") or idea["Caption"][:120])
            script = writer.write_mock(mock_dir, item) if mock_dir else writer.write_live(voice, item, studies)
        except Exception as exc:  # noqa: BLE001 - one failed idea must not lose the others
            # PubMed down, the model API failing or a missing mock reply: this idea goes to review
            # with the reason, and the rest of the approved ideas still get their scripts.
            reason = f"{type(exc).__name__}: {exc}"[:200]
            print(f"  ! script step failed for {idea['short_code']}: {reason}", file=sys.stderr)
            out.append({**idea, "Stage": "Needs review", "Script check": f"script step failed: {reason}"})
            continue
        problems = writer.check_shape(script) + research.check_citations(script, studies)
        vh = script.get("visual_hook") if isinstance(script.get("visual_hook"), dict) else {}
        hooks = (script.get("verbal_hooks") or []) + ["", "", ""]
        out.append(
            {
                **idea,
                "Stage": "Needs review" if problems else "Scripted",
                "Hook 1": hooks[0], "Hook 2": hooks[1], "Hook 3": hooks[2],
                "Visual hook": (f"{vh.get('opening_shot', '')} Props: {vh.get('props', '')}. "
                                f"Camera: {vh.get('camera_angle', '')}. Movement: {vh.get('movement', '')}.") if vh else "",
                "Script": script.get("script", ""),
                "Post caption": script.get("caption", ""),
                "CTA": script.get("cta", ""),
                "Sources": "; ".join(f"{c.get('claim', '')} ({research.pubmed_url(c.get('pmid', ''))})"
                                     for c in (script.get("claims") or []) if isinstance(c, dict)),
                "Script check": "OK" if not problems else " | ".join(problems),
                "_script": script,
                "_studies": studies,
            }
        )
    return out


def scripts_md(rows: list[dict]) -> str:
    lines = ["# Scripts written for approved ideas", ""]
    for r in rows:
        if "_script" not in r:
            continue
        s = r["_script"]
        lines += [
            f"## From @{r['Creator']} ({r['Outlier score']}x normal)",
            f"Original: {r['Video URL']}",
            f"Board stage: **{r['Stage']}** (check: {r['Script check']})",
            "",
            f"Angle: {s['angle']}",
            "",
            "Verbal hooks:",
            *[f"{i}. {h}" for i, h in enumerate(s['verbal_hooks'], 1)],
            "",
            f"Visual hook: {r['Visual hook']}",
            "",
            "Script:",
            "",
            *[f"> {line}" if line else ">" for line in s["script"].splitlines()],
            "",
            f"Caption: {s['caption']}",
            "",
            f"CTA: {s['cta']}",
            "",
            "Claims and sources:",
            *[f"- {c['claim']} (PubMed {c['pmid']})" for c in s.get("claims", [])],
            "",
        ]
    return "\n".join(lines)


# ---------- CLI ----------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("scan")
    a.add_argument("--offline", type=Path, help="folder of saved Apify JSON instead of a live run")
    a.add_argument("--creators", type=Path, default=ROOT / "config" / "creators.csv")
    a.add_argument("--settings", type=Path, default=ROOT / "config" / "settings.json")
    a.add_argument("--today", help="YYYY-MM-DD, to replay saved data as of that day")
    a.add_argument("--out", type=Path, default=Path("."))
    b = sub.add_parser("script")
    b.add_argument("--ideas", type=Path, required=True)
    b.add_argument("--approve", type=Path, required=True, help="file with one approved video code per line")
    b.add_argument("--voice", type=Path, default=ROOT / "config" / "voice.md")
    b.add_argument("--research", type=Path, help="saved PubMed results; leave out to search PubMed live")
    b.add_argument("--mock-ai", type=Path, help="folder of saved AI replies; leave out to call Claude")
    b.add_argument("--out", type=Path, default=Path("."))
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    if args.cmd == "scan":
        settings = {**outliers.DEFAULTS, **load_settings(args.settings)}
        now = (
            datetime.fromisoformat(args.today).replace(tzinfo=timezone.utc)
            if args.today else datetime.now(timezone.utc)
        )
        creators = [c["username"] for c in load_creators(args.creators)]
        if args.offline:
            rows = load_offline(args.offline)
        else:
            token = os.environ.get("APIFY_TOKEN")
            if not token:
                print("Set APIFY_TOKEN, or use --offline with saved data.", file=sys.stderr)
                return 2
            try:
                rows = fetch_apify(creators, settings.get("videos_per_creator", 30), token)
            except ApifyError as e:
                print(f"Scan stopped: {e}. Nothing was written.", file=sys.stderr)
                return 1
        results, unusable = scan(rows, now, settings, creators)
        ideas = idea_rows(results)
        (args.out / "outlier-report.md").write_text(
            report_md(results, ideas, now, settings["outlier_threshold"], unusable), encoding="utf-8"
        )
        (args.out / "ideas.json").write_text(json.dumps(ideas, indent=2, ensure_ascii=False), encoding="utf-8")
        write_board_csv(ideas, args.out / "board-ideas.csv")
        print(f"{len(ideas)} outliers from {len(results)} creators -> {args.out}")
        return 0

    ideas = json.loads(args.ideas.read_text(encoding="utf-8"))
    approved = {l.strip() for l in args.approve.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}
    voice = args.voice.read_text(encoding="utf-8") if args.voice.exists() else ""
    research_data = research.load_saved(args.research) if args.research else None
    if not args.mock_ai and not os.environ.get("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY, or use --mock-ai with saved replies.", file=sys.stderr)
        return 2
    rows = script_ideas(ideas, approved, voice, research_data, args.mock_ai)
    write_board_csv(rows, args.out / "board-after-scripts.csv")
    (args.out / "scripts.md").write_text(scripts_md(rows), encoding="utf-8")
    done = sum(1 for r in rows if r.get("Stage") == "Scripted")
    review = sum(1 for r in rows if r.get("Stage") == "Needs review")
    print(f"{done} scripted, {review} need review, {len(rows) - done - review} still waiting for approval")
    return 0


if __name__ == "__main__":
    sys.exit(main())
