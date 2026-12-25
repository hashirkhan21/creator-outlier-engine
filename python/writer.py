"""Script writer: turn an approved outlier into a script in the coach's own voice.

The prompt gives the model:
  * the coach's voice profile (config/voice.md): how they talk, their story, audience
  * the outlier: caption, transcript, views vs. that creator's normal
  * the PubMed studies the research step found, as the ONLY allowed sources

and asks for structured JSON (see SCRIPT_SCHEMA): 3 verbal hooks, a visual
hook, the script, a caption, a call to action, and every health claim paired
with the PubMed ID it rests on. research.check_citations() then verifies those IDs.

Live mode calls the Claude API through the official `anthropic` Python SDK
(pip install anthropic). Mock mode reads saved replies from samples/mock-ai/,
so the rest of the pipeline can be run and tested with no API key.
"""
from __future__ import annotations

import json
from pathlib import Path

MODEL = "claude-opus-5-6"

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "angle": {"type": "string", "description": "One line: the coach's own take on why this idea works"},
        "verbal_hooks": {"type": "array", "items": {"type": "string"}},
        "visual_hook": {
            "type": "object",
            "properties": {
                "opening_shot": {"type": "string"},
                "props": {"type": "string"},
                "camera_angle": {"type": "string"},
                "movement": {"type": "string"},
            },
            "required": ["opening_shot", "props", "camera_angle", "movement"],
            "additionalProperties": False,
        },
        "script": {"type": "string"},
        "caption": {"type": "string"},
        "cta": {"type": "string"},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"claim": {"type": "string"}, "pmid": {"type": "string"}},
                "required": ["claim", "pmid"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["angle", "verbal_hooks", "visual_hook", "script", "caption", "cta", "claims"],
    "additionalProperties": False,
}

SYSTEM = """You write short-form video scripts (30-60 seconds spoken) for one health coach.
Write in the coach's voice as described in the voice profile. Do not copy the original creator's
wording: take the idea and why it worked, and make it the coach's own.
Health claims: every factual health claim in the script must be listed in "claims" with the PubMed ID
of one of the studies provided. Use only those studies. If no provided study supports a claim, leave
the claim out of the script. Never invent a study, statistic or PubMed ID.
Give exactly 3 verbal hooks, each under 15 words."""


def build_prompt(voice: str, item: dict, studies: list[dict]) -> str:
    study_lines = "\n".join(
        f"- PMID {s['pmid']}: {s['title']} ({s.get('journal', '')}, {s.get('year', '')})" for s in studies
    ) or "- (none found: write the script without health claims)"
    return (
        f"<voice_profile>\n{voice.strip()}\n</voice_profile>\n\n"
        f"<outlier>\nCreator: @{item['creator']} ({item['platform']})\n"
        f"Views: {item['views']:,}, about {item['score']:.1f}x this creator's normal\n"
        f"Caption: {item['caption']}\nTranscript: {item['transcript'] or '(none)'}\n</outlier>\n\n"
        f"<studies>\n{study_lines}\n</studies>\n\n"
        "Write the script for the coach to film."
    )


def write_live(voice: str, item: dict, studies: list[dict]) -> dict:
    import anthropic  # imported here so mock mode needs no packages

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCRIPT_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": build_prompt(voice, item, studies)}],
    )
    if response.stop_reason != "end_turn":  # e.g. refusal, max_tokens, schema_enforcement_failed
        raise RuntimeError(f"no usable script: stop_reason={response.stop_reason}")
    text = next(b.text for b in reversed(response.content) if b.type == "text")
    return json.loads(text)


def write_mock(mock_dir: Path, item: dict) -> dict:
    path = Path(mock_dir) / f"{item['short_code']}.json"
    if not path.exists():
        raise FileNotFoundError(f"no saved reply for {item['short_code']} in {mock_dir}")
    return json.loads(path.read_text(encoding="utf-8"))


def check_shape(script: dict) -> list[str]:
    problems = []
    hooks = script.get("verbal_hooks") or []
    if len(hooks) != 3:
        problems.append(f"expected 3 verbal hooks, got {len(hooks)}")
    for h in hooks:
        if len(h.split()) > 15:
            problems.append(f"hook over 15 words: \"{h}\"")
    for key in ("script", "caption", "cta"):
        if not str(script.get(key, "")).strip():
            problems.append(f"{key} is empty")
    return problems
