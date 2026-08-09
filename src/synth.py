"""Phase 0: synthesize one line with Sarvam BulBul v3 and save it as mp3"""

import base64
import os
import json
import re

import requests
import yaml
from dotenv import load_dotenv
from translate import translate_line
from pathlib import Path
from refine import refine_script

from cast import cast_script, load_script

load_dotenv()

SARVAM_ENDPOINT = "https://api.sarvam.ai/text-to-speech"
SETTINGS_PATH = "config/settings.yaml"
MERGE_CHAR_CAP = (
    900  # merge same-speaker lines up to this English length (under Mayura's 1000 cap)
)


def _settings(path: str = SETTINGS_PATH) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def synth_line(
    text: str,
    speaker: str,
    out_path: str,
    target_language_code: str = "kn-IN",
    temperature: float = 0.6,
    pace: float = 1.0,
) -> str:
    """Send one line to Bulbul v3, decode the base64 audio, write mp3, return path."""
    api_key = os.environ["SARVAM_API_KEY"]  # raises if missing

    response = requests.post(
        SARVAM_ENDPOINT,
        headers={"api-subscription-key": api_key},
        json={
            "text": text,
            "target_language_code": target_language_code,  # from config, not hardcoded
            "model": "bulbul:v3",
            "speaker": speaker,
            "output_audio_codec": "mp3",
            "temperature": temperature,
            "pace": pace,
        },
        timeout=60,
    )
    response.raise_for_status()

    # Response shape: {"audios": ["<base64-mp3>", ...]}
    audio_b64 = response.json()["audios"][0]
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(audio_b64))

    return out_path


def synth_script(
    script: dict, out_root: str = "data/episodes", limit: int | None = None
) -> str:
    """Translate each line to Language set in configs, synthesize with it's speaker, write numbered
    mp3 + a manifest. `limit` synthesizes only the first N lines (for smoke testing)"""
    cfg = _settings()
    lang = cfg["language"]
    temp = cfg["synth"]["temperature"]
    pace = cfg["synth"]["pace"]
    mode = cfg["synth"]["translate_mode"]

    lines = cast_script(script)
    if limit:
        lines = lines[:limit]

    # Merge consecutive same-speaker lines into segments (translation context + prosody)
    segments = []
    for idx, line in enumerate(lines, start=1):
        if (
            segments
            and segments[-1]["speaker"] == line["speaker"]
            and len(segments[-1]["text"]) + 1 + len(line["text"]) <= MERGE_CHAR_CAP
        ):
            seg = segments[-1]
            seg["text"] += " " + line["text"]
            seg["line_indices"].append(idx)
        else:
            segments.append(
                {
                    "speaker": line["speaker"],
                    "character": line["character"],
                    "gender": line["gender"],
                    "text": line["text"],
                    "line_indices": [idx],
                }
            )

    slug = re.sub(r"[^a-z0-9]+", "-", script["title"].lower()).strip("-")
    ep_dir = Path(out_root) / slug
    ep_dir.mkdir(parents=True, exist_ok=True)

    # Phase A: translate every segment (raw Mayura output, per-segment, no context).
    for i, seg in enumerate(segments, start=1):
        seg["translation_raw"] = translate_line(
            seg["text"],
            target_language_code=lang,
            mode=mode,
            speaker_gender=seg["gender"],
        )
        print(f"  translated {i:04d}/{len(segments)}")

    # Phase B: whole-episode consistency proofread. Fixes T-V/register, pronoun+kinship
    # consistency, and name spelling that per-segment Mayura can't see.
    if cfg["synth"].get("refine_translation"):
        print("  refining...")
        refine_script(segments, language_code=lang)
    else:
        for seg in segments:
            seg["translation"] = seg["translation_raw"]

    # Phase C: synthesize every segment from the (possibly repaired) translation.
    manifest = []

    for i, seg in enumerate(segments, start=1):
        translated = seg["translation"]
        mp3 = ep_dir / f"{i:04d}_{seg['speaker']}.mp3"
        synth_line(
            translated,
            speaker=seg["speaker"],
            out_path=str(mp3),
            target_language_code=lang,
            temperature=temp,
            pace=pace,
        )
        manifest.append(
            {
                "index": i,
                "character": seg["character"],
                "speaker": seg["speaker"],
                "english": seg["text"],
                "translation_raw": seg["translation_raw"],
                "translation": translated,
                "mp3": str(mp3),
            }
        )
        print(f"  {i:04d} {seg['speaker']:>10} | {translated[:48]}")

    (ep_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return str(ep_dir)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
        path = sys.argv[1]
    else:
        found = list(Path("data/scripts").glob("*.json"))
        if not found:
            raise SystemExit("no script found - run `python src/script.py` first")
        path = str(max(found, key=os.path.getmtime))

    # Optional: `python src/synth.py 4` synthesizes only the first 4 lines for initial testing
    limit = next((int(a) for a in sys.argv[1:] if a.isdigit()), None)

    script = load_script(path)
    print(f"Synthesizing: {script['title']} (limit={limit or 'all'})")
    ep = synth_script(script, limit=limit)
    print(f"\nEpisode -> {ep}")
