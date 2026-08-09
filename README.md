# Folk-Tale Engine

A from-scratch pipeline that turns public-domain Indian folk tales into multi-voice
vernacular audio episodes (Malayalam today; the target language is config-driven),
auto-published to YouTube, with a quality eval layer comparing **Sarvam Bulbul v3**
against an ElevenLabs baseline.

It is mostly a **pipeline** — a plain function chain (`source → script → cast → translate
→ refine → synth → assemble → package → publish`). The deterministic stages stay a function
chain; the one stage with genuinely open-ended reasoning — **script** — is an agentic
research+refine loop (Claude Opus + a Tavily search tool). Right tool per stage, described honestly.

## Pipeline
1. **source** — pick a public-domain tale
2. **script** — Claude Opus retells it as a structured multi-character script (English)
3. **cast** — map each character → a fixed, gender-matched Bulbul voice
4. **translate** — Sarvam Mayura translates each speaker-run to the target language (`classic-colloquial`)
5. **refine** — one whole-episode Claude Opus pass fixes discourse errors Mayura can't see
   (T-V/honorific register, cross-segment pronoun/kinship, name spelling)
6. **synth** — Bulbul v3 (REST) generates audio per segment (≤2,500 chars/request)
7. **assemble** — stitch segments with pacing/pauses (ffmpeg/pydub)
8. **package** — title-card video + thumbnail + metadata
9. **publish** — YouTube Data API upload (toggleable)
10. **eval** — Bulbul vs ElevenLabs, and Opus vs Sarvam refine: naturalness, pronunciation, latency, cost

## Decisions log
*Every "why" lives here — this is the interview defense.*

- **Bulbul v3 is the hero voice; ElevenLabs is eval-only.** ElevenLabs never appears in
  published audio — a competitor's voice on a Sarvam-facing channel is an own-goal. It
  exists only as the baseline Bulbul is measured against on Indian-language axes.
- **Claude Opus for script-gen, not Sarvam Arya.** The interview story lives on the
  *voice* layer, where Sarvam is the hero. Opus is the safer quality bet for structured,
  dramatic multi-character scripts; using it for text doesn't weaken the Sarvam narrative.
- **The script stage is a real agent — and that's a deliberate, honest choice.** Researching
  lesser-known regional/mythological tales is genuinely open-ended (which sources, is the draft
  good enough, refine), so it's an agentic tool-use loop: Opus + a Tavily search tool that
  researches → drafts → self-critiques → refines, with a capped iteration count. The *rest* of
  the pipeline is deterministic and stays a function chain. The point isn't "avoid agents" — it's
  *use the right tool per stage and label it accurately.* Agent-washing the deterministic stages
  would be the real own-goal.
- **Content lane: heavier material, not children's fables.** Mythology, regional epics, and
  local-hero folklore — dramatic, multi-character material that actually showcases Bulbul's
  multi-voice + emotion range (Phase 2). Public-domain *tradition*, retold in our own words (not
  a copyrighted retelling); told respectfully (religious/regional sensitivity on a live channel).
- **Target language is config-driven (Malayalam today).** One key in `config/settings.yaml`
  drives Mayura, the refine pass, and Bulbul; the whole pass is language-agnostic, so switching
  to Kannada/Hindi is a one-line change. Malayalam is the current lane; we rate output by ear.
- **Opus proofreads the translation; Sarvam-105B is the eval baseline.** Mayura translates one
  speaker-run at a time, so it can't see the addressee or the whole story — leaving T-V/honorific,
  cross-segment pronoun/kinship, and name-spelling errors. A single whole-episode Opus pass repairs
  *only* those classes (it never re-translates; Mayura's register is the product). Sarvam-105B does
  the same job well, but its starter-tier 4,096-token output cap forces chunking, which sacrifices the
  single-context consistency the fix depends on — so it's kept as the eval baseline Opus is measured against.
- **REST, not streaming.** Episodes are pre-rendered, so there's no latency benefit to
  streaming synthesis — REST is simpler and sufficient.
- **Chunk per line, ≤2,500 chars.** Bulbul v3 caps input at 2,500 chars/request; lines
  are short anyway, so per-line chunking respects the cap for free.
- **Fixed cast up front.** Hosts/characters stay consistent across episodes.
- **Voice + prosody chosen by parameter sweep, not vibes.** Bulbul v3 has no SSML, so
  prosody is dialed in empirically: swept `mode × speaker × temperature × pace`, listened,
  and picked. House style = narrator **ritu**, `classic-colloquial`, **temp 0.8 / pace 0.9**.
  (kavitha had more natural prosody but ritu's timbre won; kavitha kept as a character voice.)
- **v3 speaker roster verified by live API probe, not docs.** The docs disagreed on the
  roster and even the API's own error-list contained a phantom name (`niharika` 400s). Lesson:
  probe, don't trust the list.
- **Translation mode = `classic-colloquial`.** `modern-colloquial`/`code-mixed` transliterate
  English nouns into Kannada script (ಕ್ಲೆವರ್ ಫಾಕ್ಸ್), which guts the vernacular-naturalness
  pitch. Modernity belongs in the *script* (Opus, English), not the translation stage.
- **Secrets in `.env`, cast/settings in YAML.** The cast is human-edited, so YAML; keys
  are secret, so `.env` (gitignored).

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in keys
```

## Status
**Generation half works end-to-end:** `script → cast → translate → refine → synth` produce a
full multi-voice Malayalam episode (mp3s + manifest under `data/episodes/<slug>/`).
Run it with `.venv/bin/python src/synth.py` (append a number to limit lines for a cheap test).

**Not built yet:** `assemble.py` (stitch to one episode), `package.py`, `publish.py`,
`pipeline.py`/`run_daily.py` (orchestration), and the entire `eval/` layer (the stated differentiator).
