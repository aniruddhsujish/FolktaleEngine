"""Phase 1: cast - map each script line's role to a fixed Bulbul speaker (voices.yaml).

The narrator is one fixed voice. Each declared character gets a distinct, gender-
matched voice from its pool, consistent across the whole episode. Deterministic;
no model calls. This is the validation gate: a bad speaker or an exhausted voice
pool fails here, before synth."""

import json
import os
from pathlib import Path

import yaml

VOICES_PATH = "config/voices.yaml"
NARRATOR_GENDER = "Female"


def _voices(voices_path: str = VOICES_PATH) -> tuple[str, list[str], list[str]]:
    """(narrator voice, male pool, female pool) from voices.yaml."""
    with open(voices_path) as f:
        cfg = yaml.safe_load(f)
    return cfg["narrator"], list(cfg["male_voices"]), list(cfg["female_voices"])


def load_script(path: str) -> dict:
    """Load a saved script JSON (from script.save_script)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cast_script(script: dict, voices_path: str = VOICES_PATH) -> list[dict]:
    """Resolve every line to a Bulbul voice. Raises on bad gender, exhausted pool,
    or a speaker that isn't 'narrator' or a declared character."""
    narrator, male_pool, female_pool = _voices(voices_path)
    pools = {"male": male_pool, "female": female_pool}

    # Assign each declared character a gender-matched voice
    voice_of: dict[str, str] = {}
    gender_of = {
        ch["name"]: ch["gender"].capitalize() for ch in script["characters"]
    }  # Male/Female
    for ch in script["characters"]:
        pool = pools.get(ch["gender"])
        if pool is None:
            raise ValueError(
                f"character {ch['name']!r}: unknown gender {ch['gender']!r}"
            )
        if not pool:
            raise ValueError(
                f"out of {ch['gender']} voices for {ch['name']!r} - "
                f"add more to {ch['gender']}_voices in voices.yaml"
            )
        voice_of[ch["name"]] = pool.pop(0)

    cast_lines = []
    for i, line in enumerate(script["lines"]):
        sp = line["speaker"]
        if sp == "narrator":
            voice, gender = narrator, NARRATOR_GENDER
        elif sp in voice_of:
            voice, gender = voice_of[sp], gender_of[sp]
        else:
            raise ValueError(
                f"line {i}: speaker {sp!r} is neither 'narrator' nor a declared "
                f"character ({sorted(voice_of)})"
            )
        cast_lines.append(
            {"character": sp, "speaker": voice, "gender": gender, "text": line["text"]}
        )
    return cast_lines


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        found = list(Path("data/scripts").glob("*.json"))
        if not found:
            raise SystemExit("no script found - run `python src/script.py` first")
        path = str(max(found, key=os.path.getmtime))

    script = load_script(path)
    print(f"Casting: {script['title']}\n")
    for line in cast_script(script):
        print(f"{line['speaker']:>10} [{line['character']}] {line['text']}")
