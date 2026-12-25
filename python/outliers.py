"""Outlier detection: which of a creator's recent videos beat their own normal.

A video's outlier score is its views divided by the creator's typical views,
where "typical" is the median of that creator's OTHER videos in the same window.
The median is used instead of the average so that one huge video does not
raise the bar for every other video (and hide the next outlier).

Rules (all configurable in config/settings.json):
  * only videos between min_age_days and max_age_days old are scored, because
    a video posted a few hours ago has not collected its views yet
  * a creator needs at least min_baseline_videos other videos in the window,
    otherwise there is no fair "normal" to compare against and the creator is
    reported as "not enough videos" instead of guessed at
  * a video is an outlier when score >= outlier_threshold (default 3.0x)

Input rows follow the field names of Apify's Instagram Reel Scraper output
(url, shortCode, ownerUsername, caption, timestamp, videoPlayCount,
videoViewCount, likesCount, commentsCount). Rows from other platforms can be
mapped to the same names before scoring.
"""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

DEFAULTS = {
    "outlier_threshold": 3.0,
    "min_age_days": 2,
    "max_age_days": 30,
    "min_baseline_videos": 5,
}


@dataclass
class Video:
    creator: str
    platform: str
    url: str
    short_code: str
    caption: str
    posted: datetime
    views: int
    likes: int
    comments: int
    transcript: str = ""

    @property
    def engagement_rate(self) -> float:
        return (self.likes + self.comments) / self.views if self.views else 0.0


@dataclass
class Scored:
    video: Video
    baseline: float
    score: float
    is_outlier: bool = False


@dataclass
class CreatorResult:
    creator: str
    scored: list[Scored] = field(default_factory=list)
    skipped_reason: str = ""
    normal: float = 0.0  # median views across the whole window
    too_new: int = 0  # videos younger than min_age_days, left out until they settle

    @property
    def outliers(self) -> list[Scored]:
        return [s for s in self.scored if s.is_outlier]


def parse_time(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value > 1e11:  # epoch milliseconds, as some scrapers send them
            value = value / 1000
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if re.fullmatch(r"\d{9,13}(?:\.\d+)?", text):
        return parse_time(float(text))  # epoch seconds or ms sent as text, as CSV exports do
    text = re.sub(r"\s*(?:UTC|GMT)$", "+00:00", text, flags=re.IGNORECASE).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


_SUFFIX = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}


def _count(value) -> int:
    """A view, like or comment count. Hidden counts come back as -1, and some exports send
    text: "1,234", "1234.0" or "1.2M". All become a usable number (0 when unknown)."""
    if value in (None, "") or isinstance(value, bool):
        return 0
    text = str(value).strip().replace(",", "").lower()
    scale = _SUFFIX.get(text[-1:], 1)
    if scale > 1:
        text = text[:-1].strip()
    try:
        n = float(text) * scale
    except ValueError:
        return 0
    if not math.isfinite(n):
        return 0
    return max(round(n), 0)


def video_from_apify(row: dict, platform: str = "instagram") -> Video | None:
    """Map one Apify dataset row to a Video. Returns None for rows that can't be scored."""
    views = row.get("videoPlayCount") or row.get("videoViewCount") or row.get("playCount") or 0
    posted = parse_time(row.get("timestamp"))
    creator = row.get("ownerUsername") or ""
    url = row.get("url") or ""
    views = _count(views)
    if not (creator and url and posted) or views <= 0:
        return None
    return Video(
        creator=creator,
        platform=platform,
        url=url,
        short_code=row.get("shortCode") or url.rstrip("/").rsplit("/", 1)[-1],
        caption=(row.get("caption") or "").strip(),
        posted=posted,
        views=views,
        likes=_count(row.get("likesCount")),
        comments=_count(row.get("commentsCount")),
        transcript=(row.get("transcript") or "").strip(),
    )


def score_creator(videos: list[Video], now: datetime, settings: dict | None = None) -> CreatorResult:
    s = {**DEFAULTS, **(settings or {})}
    creator = videos[0].creator if videos else ""
    lo = now - timedelta(days=s["max_age_days"])
    hi = now - timedelta(days=s["min_age_days"])
    window = [v for v in videos if lo <= v.posted <= hi]
    too_new = sum(1 for v in videos if v.posted > hi)
    # the same video can come back twice from a scraper; keep the newest numbers
    by_code: dict[str, Video] = {}
    for v in window:
        if v.short_code not in by_code or v.views > by_code[v.short_code].views:
            by_code[v.short_code] = v
    window = list(by_code.values())

    result = CreatorResult(creator=creator, too_new=too_new)
    if len(window) < s["min_baseline_videos"] + 1:
        result.skipped_reason = (
            f"not enough videos: {len(window)} in the {s['min_age_days']}-{s['max_age_days']} day window, "
            f"needs {s['min_baseline_videos'] + 1}"
        )
        return result
    result.normal = statistics.median(v.views for v in window)
    for v in window:
        others = [o.views for o in window if o is not v]
        baseline = statistics.median(others)
        sc = Scored(video=v, baseline=baseline, score=v.views / baseline if baseline else 0.0)
        sc.is_outlier = sc.score >= s["outlier_threshold"]
        result.scored.append(sc)
    result.scored.sort(key=lambda x: x.score, reverse=True)
    return result


def group_by_creator(videos: list[Video]) -> dict[str, list[Video]]:
    out: dict[str, list[Video]] = {}
    for v in videos:
        out.setdefault(v.creator.lower(), []).append(v)
    return out
