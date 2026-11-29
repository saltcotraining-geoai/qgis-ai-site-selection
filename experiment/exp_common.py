"""Shared helpers for the AI-vs-GIS experiment (no QGIS needed).

Folder layout created by the experiment scripts:

    experiment/
      prompts/                    prompt templates (edit these, not the filled copies)
      runs/
        prompts_filled/           prompts with the data inventory and criteria filled in
        arm1/<run_id>/            AI-written PyQGIS script, its log and arm1_result.geojson
        arm2/<run_id>/            the AI's JSON answer and arm2_result.geojson
        arm3/<run_id>/            the AI's config, the Phase 2 run it produced, arm3_result.geojson
      data_inventory.json / .md   what is in dataset/ (layers, fields, CRS, highway values)
      experiment_report.md        written by evaluate.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

EXPERIMENT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EXPERIMENT_DIR.parent
RUNS_DIR = EXPERIMENT_DIR / "runs"
PROMPTS_DIR = EXPERIMENT_DIR / "prompts"
ARMS = ("arm1", "arm2", "arm3")
ID_FIELDS = ("source_id", "osm_id", "full_id", "fid", "id")

sys.path.insert(0, str(PROJECT_DIR))  # so site_common / config are importable


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def norm_id(value) -> str | None:
    """Make IDs comparable: 123456, 123456.0 and "123456" all become "123456"."""
    if value is None or value == "":
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if re.fullmatch(r"-?\d+\.0+", text):
        text = text.split(".")[0]
    return text


def feature_ids(geojson: dict) -> tuple[list[str], str | None]:
    """IDs of a FeatureCollection, using the first ID field that the features carry."""
    ids, used = [], []
    for feature in geojson.get("features", []):
        props = feature.get("properties") or {}
        # per feature: the first ID field it actually has (AI output can be inconsistent)
        field = next((c for c in ID_FIELDS if norm_id(props.get(c)) is not None), None)
        if field:
            ids.append(norm_id(props[field]))
            used.append(field)
    if not used:
        return [], None
    return ids, max(set(used), key=used.count)


def extract_json(text: str):
    """Pull the first JSON object out of an AI answer (it often adds prose or ``` fences)."""
    # Candidates: the content of every ``` fence first, then a balanced {...} block starting
    # at EVERY "{" in the text. Prose before the JSON can contain braces (e.g. "{name}"),
    # so stopping at the first "{" is not enough. String contents are skipped while
    # counting braces, so a "}" inside a value does not end the block early.
    candidates = [m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)]
    start = text.find("{")
    for begin in [i for i, ch in enumerate(text) if ch == "{"]:
        depth, in_str, esc = 0, False, False
        for i in range(begin, len(text)):
            ch = text[i]
            if in_str:
                esc = (ch == "\\") and not esc
                if ch == '"' and not esc:
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidates.append(text[begin:i + 1])
                    break
    # Prefer the object that looks like an answer (has the keys our prompts ask for).
    def looks_like_answer(c: str) -> bool:
        return any(f'"{k}"' in c for k in ("selected", "criteria"))
    candidates.sort(key=lambda c: (not looks_like_answer(c), -len(c)))
    problems = []
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
        # Copy/paste artefact, not an AI error: copying a chat answer as formatted text
        # (instead of from the code block) escapes Markdown characters, e.g. min\_area\_sqm.
        # "\_", "\*", "\#", "\[" ... are never valid JSON, so undoing them cannot hide a real mistake.
        unescaped = re.sub(r"\\([_*#\[\]()~`>|-])", r"\1", candidate)
        if unescaped != candidate:
            try:
                value = json.loads(unescaped)
                print("[NOTE] Removed Markdown escapes (e.g. min\\_area -> min_area) added when the reply was "
                      "copied as formatted text. Next time use the code block's copy button.")
                return value
            except json.JSONDecodeError:
                candidate = unescaped
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as error:
            line = candidate.splitlines()[error.lineno - 1] if candidate.splitlines() else ""
            problems.append(f"line {error.lineno}, column {error.colno}: {error.msg}\n      >>> {line.strip()[:120]}")
    # Explain WHY, so a copy/paste slip can be told apart from a real AI error.
    if not text.strip():
        hint = "the file is EMPTY - the reply was not pasted/saved."
    elif start < 0:
        hint = "there is no '{' at all - only prose was saved, or the wrong text was copied."
    elif not candidates:
        hint = "a '{' was found but never closed - the reply was cut off while copying (copy the whole block)."
    else:
        hint = "the JSON is malformed:\n    " + "\n    ".join(problems) + \
               "\n  If this is how the AI wrote it (comments, trailing commas, smart quotes), that is a valid" \
               "\n  finding: record it. If it is a copy/paste slip, copy the reply again."
    raise ValueError(f"No valid JSON object found in the AI answer ({len(text):,} characters): {hint}")


def write_meta(run_dir: Path, **meta) -> None:
    """run_meta.json: who/what/when for one run - needed to report the experiment honestly."""
    path = run_dir / "run_meta.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    old.update(meta)
    path.write_text(json.dumps(old, indent=2, ensure_ascii=False), encoding="utf-8")


def run_dir_for(arm: str, run_id: str) -> Path:
    if arm not in ARMS:
        raise ValueError(f"arm must be one of {ARMS}")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", run_id):
        raise ValueError("run id may contain only letters, digits, _ . -")
    path = RUNS_DIR / arm / run_id
    path.mkdir(parents=True, exist_ok=True)
    return path
