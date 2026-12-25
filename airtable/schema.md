# Airtable base: Content Engine

Two tables. Import the CSVs in this folder to start, then set the field types below.

## Creators

| Field | Type | Notes |
|---|---|---|
| Username | Single line text | handle without @ |
| Platform | Single select | Instagram, TikTok, YouTube Shorts |
| Niche | Single line text | what they cover, for your own reference |
| Active | Checkbox | untick to pause a creator without deleting them |

## Ideas (the board)

| Field | Type | Notes |
|---|---|---|
| Idea | Single line text | primary field |
| Stage | Single select | Idea, Approved, Rejected, Saved, Scripted, Needs review, Filming, Editing, Published |
| Creator, Platform, Video URL | Text / URL | where the idea came from |
| Posted, Found on | Date | |
| Views, Creator normal (median) | Number | |
| Outlier score | Number (1 decimal) | views ÷ creator's normal |
| Engagement rate | Percent | (likes + comments) ÷ views |
| Caption, Transcript | Long text | |
| Research query | Single line text | short PubMed search, e.g. "postprandial walking glucose" |
| Hook 1, Hook 2, Hook 3 | Long text | verbal hooks |
| Visual hook | Long text | opening shot, props, camera angle, movement |
| Script, Post caption, CTA | Long text | |
| Sources | Long text | PubMed IDs behind each claim |
| Script check | Single line text | OK, or why it needs review |
| Last modified | Last modified time | the script scenario watches this |

## Views to create

- **Board** (Kanban grouped by Stage): the daily workspace. Drag a card from Idea to Approved, Rejected or Saved.
- **Today's outliers** (Grid, Found on = today, sorted by Outlier score).
- **Ready to film** (Grid, Stage = Scripted).
- **Needs review** (Grid, Stage = Needs review): scripts where a claim didn't match a study the search returned.
