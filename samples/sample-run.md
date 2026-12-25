# Sample run (fictional data)

Run on 2026-12-25 against the saved sample data in this folder. Creators, videos and transcripts are invented; PubMed IDs are placeholders; AI replies are saved examples.

```
$ python pipeline.py scan --offline ../samples/apify --today 2026-12-25 --out ../samples
3 outliers from 3 creators -> ../samples
$ python pipeline.py script --ideas ../samples/ideas.json --approve ../samples/approved.txt --research ../samples/pubmed/research.json --mock-ai ../samples/mock-ai --out ../samples
1 scripted, 1 need review, 1 still waiting for approval
```

## Outlier report, 2026-12-25

3 new outliers (at least 3x the creator's normal views).
1 scraped rows had no views, date or link and were skipped.

| Score | Creator | Views | Normal | Engagement | Video |
|---|---|---|---|---|---|
| 5.1x | @glucose.coach.sample | 96,500 | 18,976 | 8.3% | [3 'healthy' foods that spiked my glucose more than](https://www.instagram.com/reel/GCSX0/) |
| 5.0x | @lowcarb.lab.sample | 214,000 | 43,123 | 8.0% | [A 10-minute walk after dinner, here's my glucose g](https://www.instagram.com/reel/LLSX0/) |
| 3.3x | @metabolic.mom.sample | 33,800 | 10,312 | 9.8% | [Eat your protein first at breakfast (mom of 3 edit](https://www.instagram.com/reel/MMSX0/) |

## By creator

- @glucose.coach.sample: 16 videos scored, normal 19,037 views, 1 outlier(s), best 5.1x
- @lowcarb.lab.sample: 15 videos scored, normal 46,829 views, 1 outlier(s), best 5.0x, 1 too new to score yet
- @metabolic.mom.sample: 15 videos scored, normal 11,269 views, 1 outlier(s), best 3.3x

## Scripts written for approved ideas

### From @glucose.coach.sample (5.1x normal)
Original: https://www.instagram.com/reel/GCSX0/
Board stage: **Scripted** (check: OK)

Angle: Healthy-sounding foods can still spike you, and the only way to know is to test your own body.

Verbal hooks:
1. I tested three 'healthy' breakfasts and one beat a candy bar.
2. Your healthy breakfast might be spiking you harder than dessert.
3. I wore a glucose monitor and my smoothie embarrassed me.

Visual hook: Three breakfasts lined up on the counter next to a candy bar, phone showing a glucose graph. Props: smoothie, granola bowl, flavored yogurt, candy bar, phone with CGM app. Camera: overhead, then cut to eye level for the talking part. Movement: slide the candy bar into frame last, then point at the highest food.

Script:

> Here's the thing about 'healthy' breakfasts.
> I wore a glucose monitor for two weeks and tested the three I used to eat every day.
> The granola bowl? Bigger spike than I expected.
> The smoothie? Highest of all, and that's the one I thought was perfect.
> Research with glucose monitors shows the same food can hit people very differently, so your numbers might not match mine.
> That's why I don't hand out a food list. I help you test your own.
> Pair carbs with protein and fat, and watch what changes.

Caption: My 'healthy' smoothie spiked me more than candy. Your body might react differently, which is exactly why testing beats guessing.

CTA: Comment TEST and I'll send you my 7-day food testing guide.

Claims and sources:
- The same food can cause very different glucose responses in different people (PubMed SAMPLE-102)
- Common breakfast foods can raise post-meal glucose more than expected (PubMed SAMPLE-101)

### From @lowcarb.lab.sample (5.0x normal)
Original: https://www.instagram.com/reel/LLSX0/
Board stage: **Needs review** (check: claim cites SAMPLE-999, which the research step did not return: "A walk after dinner improves sleep quality by 40 percent")

Angle: The easiest blood sugar habit is ten minutes of walking, not a new diet.

Verbal hooks:
1. Same dinner, two nights. One change flattened my glucose curve.
2. Ten minutes after dinner did more than my whole supplement shelf.
3. Don't sit down after dinner until you see this graph.

Visual hook: Two glucose graphs side by side on a phone, one spiky, one flat. Props: phone with CGM app, sneakers by the door, dinner plate. Camera: close up on the phone, then wide shot walking out the door. Movement: put the plate down, grab the sneakers, walk out of frame.

Script:

> Same dinner, two nights in a row.
> Night one, I went straight to the couch.
> Night two, I walked for ten minutes.
> Look at the difference.
> Studies on short walks after meals show the same thing: moving your muscles helps clear glucose from your blood.
> A walk after dinner also improves sleep quality by 40 percent.
> You don't need a gym. You need your shoes by the door.

Caption: Ten minutes. That's it. Try it tonight and tell me what you notice.

CTA: Comment WALK and I'll send you my after-dinner routine.

Claims and sources:
- Short walks after meals lower post-meal glucose (PubMed SAMPLE-201)
- A walk after dinner improves sleep quality by 40 percent (PubMed SAMPLE-999)

## Board after the run

See [board-after-scripts.csv](board-after-scripts.csv): GCSX0 is Scripted, LLSX0 is Needs review, MMSX0 is still an Idea waiting for approval.
