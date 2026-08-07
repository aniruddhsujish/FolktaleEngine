# Folk-Tale Engine

A from-scratch pipeline that turns public-domain Indian folk tales into multi-voice
vernacular audio episodes (Kannada), auto-published to YouTube, with a quality eval
layer comparing **Sarvam Bulbul v3** against an ElevenLabs baseline.

It is mostly a **pipeline** — a plain function chain (`source → script → cast → synth →
assemble → package → publish`). The deterministic stages stay a function chain; the one
stage with genuinely open-ended reasoning — **script** — is an agentic research+refine loop
(Claude Opus + a Tavily search tool). Right tool per stage, described honestly.

## Pipeline
1. **source** — pick a public-domain tale
2. **script** — Claude Opus retells it as a structured multi-character script
3. **cast** — map roles → fixed Bulbul voices
4. **synth** — Bulbul v3 (REST) generates audio per line (≤2,500 chars/request)
5. **assemble** — stitch lines with pacing/pauses (ffmpeg/pydub)
6. **package** — title-card video + thumbnail + metadata
7. **publish** — YouTube Data API upload (toggleable)
8. **eval** — Bulbul vs ElevenLabs: naturalness, pronunciation, latency, cost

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
- **Kannada as the target language.** Strong Sarvam-region story and a language we can
  rate by ear. Cast is config-driven (`config/voices.yaml`), so switching to Hindi/
  Malayalam is a one-line change if the naturalness gate disappoints.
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
**Phase 0 — setup & quality gate.** Scaffold done. Next: confirm Bulbul v3 endpoint +
speakers from live docs, add Sarvam key, generate one Kannada line and judge by ear.
