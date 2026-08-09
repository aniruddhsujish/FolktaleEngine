"""Phase 1 (Sarvam): consistency proofread of the machine translation.

Mayura translates one segment at a time, so it never sees the whole story or who is
addressing whom. Two error classes therefore survive every per-segment call and need
whole-episode context to fix:
  - addressee formality (T-V / honorific level): a speaker addressing an intimate, a
    child, or a social inferior must use the informal register; an elder, a superior,
    or a stranger the respectful one. Mayura has no addressee knob.
  - cross-segment consistency: one referent must keep one pronoun / number / gender,
    kinship terms must match the real relationship, names must be spelled the same.

This stage is a BOUNDED PROOFREAD, not a re-translation: Mayura's classic-colloquial
register is the product; the model only repairs the classes above, in a single
whole-episode call. It runs on Claude Opus; Sarvam-105B is kept as the eval baseline
this pass is benchmarked against.

Language-agnostic: no target-language text lives in this file; the model applies the
honorific system of whichever language it is told about.
"""

import os

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

load_dotenv()

MODEL = "claude-opus-4-8"

# Human names purely for prompt clarity; extend as new target languages are added.
LANG_NAMES = {"kn-IN": "Kannada", "hi-IN": "Hindi", "ml-IN": "Malayalam"}


class Repair(BaseModel):
    index: int = Field(description="The index of a segment you changed.")
    corrected_text: str = Field(
        description="That segment's translation with the allowed fixes applied."
    )
    note: str = Field(default="", description="Short reason for the change.")


class SubmitRepairs(BaseModel):
    repairs: list[Repair]


SYSTEM = """\
You are a native {language} editor doing a CONSISTENCY PROOFREAD of a folk-tale \
narration that a sentence-level machine-translation system produced one segment at a \
time. Because it translated each segment in isolation, it could not see the whole story \
or who is speaking to whom.

Preserve the translation's wording, dialect, and colloquial storyteller register. Do \
NOT re-translate, paraphrase, or restyle. Fix ONLY the following, and ONLY where it is \
actually wrong:

1. Addressee formality (T-V / honorific level): a speaker addressing an intimate, a \
   child, or a social inferior uses the informal register; addressing an elder, a \
   superior, or a stranger uses the respectful register. Decide from the character \
   sheet and the story.
2. Referent consistency: the same person must take the same pronoun, grammatical \
   number, and gender in every segment.
3. Honorific / verb agreement: verb endings and copulas - INCLUDING imperatives and \
   commands - must agree with the register you chose for each referent.
4. Kinship and relational terms: use the term that matches the real relationship \
   (e.g. older vs younger sibling).
5. Name spelling: transliterate every proper noun identically throughout.

Do NOT add, delete, or reorder words: only change the FORM of a word already present \
(its pronoun, honorific, verb ending, or kinship term) or fix a name's spelling. Do NOT \
change vocabulary or phrasing that is already correct, do NOT add or remove meaning, do \
NOT 'improve' style, and do NOT alter the register beyond the formality fixes above. \
Return ONLY the segments you actually change - omit every segment that is already \
correct. For each one, give its original index and the fully corrected text."""


def _payload(segments: list[dict], language: str) -> str:
    """Render the character sheet + the whole episode's segments for the proofreader."""
    lines = [f"Target language: {language}", "", "Character sheet:"]

    seen: dict[str, str] = {}  # name -> gender, first occurrence wins
    for seg in segments:
        seen.setdefault(seg["character"], seg["gender"])
    for name, gender in seen.items():
        lines.append(f"  - {name} ({gender})")

    lines += ["", "Segments (index | speaker | English | translation):"]
    for i, seg in enumerate(segments, start=1):
        lines.append(f"[{i}] {seg['character']}")
        lines.append(f"    EN: {seg['text']}")
        lines.append(f"    {language}: {seg['translation_raw']}")
    return "\n".join(lines)


def refine_script(segments: list[dict], language_code: str = "kn-IN") -> list[dict]:
    """Proofread every segment's `translation_raw` for discourse-level consistency and
    set `translation`, in a single whole-episode call. Raises if the model returns an
    index outside the episode - we never silently misalign audio to text."""
    language = LANG_NAMES.get(language_code, language_code)
    # json_schema (native structured output, NOT forced tool-calling) is what keeps this
    # compatible with adaptive thinking. Opus 4.8 rejects temperature/seed, so neither is set.
    llm = ChatAnthropic(
        model=MODEL,
        max_tokens=16000,
        thinking={"type": "adaptive"},  # genuine discourse reasoning: who addresses whom
    ).with_structured_output(SubmitRepairs, method="json_schema")

    result = llm.invoke(
        [
            SystemMessage(content=SYSTEM.format(language=language)),
            HumanMessage(content=_payload(segments, language)),
        ]
    )
    repairs = result.repairs

    # The model returns ONLY changed segments - validate as a unique subset of the episode.
    valid = set(range(1, len(segments) + 1))
    returned = [r.index for r in repairs]
    if len(returned) != len(set(returned)) or not set(returned) <= valid:
        raise ValueError(
            f"refine: returned indices {sorted(returned)} - not a unique subset of "
            f"{sorted(valid)}; refusing to misalign audio to text"
        )

    # Default every segment to its raw translation, then overwrite the changed ones.
    by_index = {r.index: r for r in repairs}
    for i, seg in enumerate(segments, start=1):
        seg["translation"] = (
            by_index[i].corrected_text if i in by_index else seg["translation_raw"]
        )
    return segments


if __name__ == "__main__":
    # Smoke test: re-proofread an already-synthesized episode's manifest and show edits.
    # (Manifests don't store gender, so we default Female here; the model infers register
    # from the names and story anyway.)
    import json
    import sys
    from pathlib import Path

    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        found = list(Path("data/episodes").glob("*/manifest.json"))
        if not found:
            raise SystemExit("no manifest found - run `python src/synth.py` first")
        path = str(max(found, key=os.path.getmtime))

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    # Accept either a manifest.json (english/translation, no gender) or a segments dump.
    segments = [
        {
            "character": d["character"],
            "gender": d.get("gender", "Female"),  # manifests don't store gender
            "text": d.get("text") or d["english"],
            "translation_raw": d.get("translation_raw")
            or d.get("translation")
            or d.get("kannada"),
        }
        for d in data
    ]

    print(f"Proofreading {len(segments)} segments from {path}\n")
    refine_script(segments)
    for i, seg in enumerate(segments, start=1):
        changed = seg["translation"] != seg["translation_raw"]
        print(f"[{i:02d}] {'CHANGED' if changed else 'same   '} {seg['character']}")
        if changed:
            print(f"     raw: {seg['translation_raw']}")
            print(f"     fix: {seg['translation']}")
