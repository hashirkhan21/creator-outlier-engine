"""Research step: find PubMed studies for a script, and check the script only cites them.

Live mode uses NCBI's public E-utilities (esearch + esummary), no key needed
for light use. Offline mode reads a saved JSON file with the same shape this
module returns, so the pipeline can be tested without network access.

The guard that matters is check_citations(): every health claim the AI writes
must point at a PubMed ID that this step actually returned. Anything else is
flagged for review instead of going onto the board as finished.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def search_pubmed(query: str, max_results: int = 5, timeout: int = 20) -> list[dict]:
    """Return [{pmid, title, journal, year}] for a query, newest-relevant first."""
    q = urllib.parse.urlencode(
        {"db": "pubmed", "term": query, "retmax": max_results, "retmode": "json", "sort": "relevance"}
    )
    with urllib.request.urlopen(f"{EUTILS}/esearch.fcgi?{q}", timeout=timeout) as r:
        ids = json.load(r)["esearchresult"].get("idlist", [])
    if not ids:
        return []
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})
    with urllib.request.urlopen(f"{EUTILS}/esummary.fcgi?{q}", timeout=timeout) as r:
        result = json.load(r)["result"]
    out = []
    for pmid in ids:
        item = result.get(pmid, {})
        out.append(
            {
                "pmid": pmid,
                "title": item.get("title", ""),
                "journal": item.get("fulljournalname", ""),
                "year": (item.get("pubdate", "") or "")[:4],
            }
        )
    return out


def load_saved(path: Path) -> dict[str, list[dict]]:
    """Saved research: {short_code: [{pmid, title, journal, year}, ...]}"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def pubmed_url(pmid: str) -> str:
    pmid = str(pmid).strip()
    if not pmid.isdigit():  # offline placeholders such as SAMPLE-101 have no page
        return f"PubMed {pmid} (placeholder)"
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"


def check_citations(script: dict, studies: list[dict]) -> list[str]:
    """Return problems with the script's sources. Empty list means it passed."""
    allowed = {str(s["pmid"]) for s in studies}
    problems = []
    claims = script.get("claims") or []
    if not claims:
        problems.append("no health claims listed: check the script makes none, or that the AI skipped the claims list")
    for c in claims:
        pmid = str(c.get("pmid", "")).strip()
        if not pmid:
            problems.append(f"claim has no source: \"{c.get('claim', '')}\"")
        elif pmid not in allowed:
            problems.append(f"claim cites {pmid}, which the research step did not return: \"{c.get('claim', '')}\"")
    return problems
