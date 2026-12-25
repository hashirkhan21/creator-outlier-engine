"""Builds the fictional sample data in samples/apify/ (deterministic, seed fixed).

The three creators are made up for this demo. Their rows use the field names of
Apify's Instagram Reel Scraper so the pipeline reads them exactly like a live run.
Edge cases are planted on purpose: a video too new to score, the same video
returned twice, and a row with no view count.
"""
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "samples" / "apify"
TODAY = datetime(2026, 12, 25, tzinfo=timezone.utc)
rng = random.Random(25)

FILLER = [
    "What I eat in a day as a metabolic health coach",
    "Answering your questions about fasting",
    "Grocery haul for stable energy",
    "My morning routine, honestly",
    "Client question: is fruit bad for blood sugar?",
    "Coffee before or after breakfast?",
    "How I plan meals for a busy week",
    "Sleep and cravings: what I noticed",
    "Three swaps I made this year",
    "Reading a nutrition label in 30 seconds",
    "Why I stopped counting calories",
    "Snack ideas that keep me full",
]

CREATORS = {
    "glucose.coach.sample": {
        "normal": 18000,
        "special": [
            {
                "days": 6, "views": 96500, "likes": 7400, "comments": 610,
                "caption": "3 'healthy' foods that spiked my glucose more than candy #cgm",
                "transcript": "I wore a glucose monitor for two weeks and tested foods people call healthy. "
                              "Number three surprised me the most. Here's what each one did to my graph.",
            },
            {
                "days": 11, "views": 37000, "likes": 2100, "comments": 140,
                "caption": "Oatmeal: overnight vs cooked, I tested both",
                "transcript": "Same oats, two ways. Here's how my glucose responded to each.",
            },
        ],
    },
    "lowcarb.lab.sample": {
        "normal": 42000,
        "special": [
            {
                "days": 4, "views": 214000, "likes": 15800, "comments": 1320,
                "caption": "A 10-minute walk after dinner, here's my glucose graph",
                "transcript": "Same dinner two nights in a row. One night I sat on the couch, the next I walked "
                              "for ten minutes after eating. Look at the difference in the curve.",
            },
            {
                "days": 1, "views": 400000, "likes": 21000, "comments": 900,
                "caption": "Posted yesterday: my honest review of glucose patches",
                "transcript": "",
                "note": "too new to score",
            },
        ],
    },
    "metabolic.mom.sample": {
        "normal": 9500,
        "special": [
            {
                "days": 9, "views": 33800, "likes": 2900, "comments": 410,
                "caption": "Eat your protein first at breakfast (mom of 3 edition)",
                "transcript": "If mornings are chaos, change one thing: protein first, then the toast. "
                              "Here's what that looks like on a school day.",
            },
        ],
        "duplicate_first_special": True,
        "row_without_views": True,
    },
}


def row(owner, code, caption, posted, views, likes, comments, transcript=""):
    return {
        "url": f"https://www.instagram.com/reel/{code}/",
        "shortCode": code,
        "ownerUsername": owner,
        "caption": caption,
        "timestamp": posted.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "videoPlayCount": views,
        "likesCount": likes,
        "commentsCount": comments,
        "transcript": transcript,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for owner, spec in CREATORS.items():
        prefix = "".join(p[0] for p in owner.split(".")).upper()
        rows = []
        for i in range(14):
            views = int(spec["normal"] * rng.uniform(0.6, 1.5))
            rows.append(
                row(owner, f"{prefix}{i:03d}", rng.choice(FILLER),
                    TODAY - timedelta(days=2 + i * 2, hours=rng.randint(0, 20)),
                    views, int(views * rng.uniform(0.04, 0.08)), int(views * rng.uniform(0.002, 0.006)))
            )
        for j, sp in enumerate(spec["special"]):
            rows.append(
                row(owner, f"{prefix}X{j}", sp["caption"], TODAY - timedelta(days=sp["days"], hours=3),
                    sp["views"], sp["likes"], sp["comments"], sp["transcript"])
            )
        if spec.get("duplicate_first_special"):
            dup = dict(rows[14])
            dup["videoPlayCount"] = rows[14]["videoPlayCount"] - 1200  # older snapshot of the same video
            rows.append(dup)
        if spec.get("row_without_views"):
            bad = row(owner, f"{prefix}BAD", "Live replay", TODAY - timedelta(days=5), 0, 0, 0)
            bad["videoPlayCount"] = None
            rows.append(bad)
        rng.shuffle(rows)
        (OUT / f"{owner}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"{owner}: {len(rows)} rows")


if __name__ == "__main__":
    main()
