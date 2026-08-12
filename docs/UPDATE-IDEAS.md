# UPDATE-IDEAS: Writers Room for Visual Creatives

A prioritized catalog of proposals for evolving Writers Room from a text-first
storytelling workshop into a comprehensive tool for visual creatives —
illustrators, comic artists, storyboard artists, cover designers, filmmakers,
and animators.

Reviewed: 2026-07-10, against branch `v3.0`.

---

## Where the project stands today

The bones are unusually good for this pivot:

- **Session engine** (`lib/session.py`, `lib/session_turns.py`) already runs
  multi-agent rounds with structured-output contracts, retries, and
  diagnostics.
- **Pipeline** (`lib/pipeline.py`) already fans a final draft out into eight
  per-asset model calls — including a `cover-brief.md` that is *already a
  visual deliverable*. The pattern (spec → call → file → index → retry
  manifest) is exactly what visual artifacts need.
- **Story state** (`lib/story_state.py`) tracks acts, tension, and pacing —
  the raw material for scene/beat extraction.
- **Custom agents** (`lib/custom_agents.py`) give us a zero-cost way to add
  visual-discipline agents (Art Director, Storyboard Artist) without touching
  the core roster.
- **Web UI** is server-rendered Jinja2 + vanilla JS with a WebSocket feed —
  easy to extend with a gallery or pipeline browser, no framework needed.

The gap: every output is prose. Visual creatives need **structured scene
data, image-ready prompts, panel scripts, boards, and (optionally) actual
images**.

## Guiding constraints (from CLAUDE.md / AGENTS.md — non-negotiable)

1. Core logic stays in `lib/`; the web layer stays thin.
2. No Docker, Node, React, Vue, or user accounts. File-based storage only.
3. Candlelight palette in `web/static/css/style.css` is preserved.
4. Anything hitting a new external provider ships as *experimental* until
   verified end-to-end (same policy as voice).
5. Prefer extending existing patterns (pipeline specs, STORY_MODES, custom
   agents) over new subsystems.

---

# Tier 1 — Foundation (no new dependencies, highest leverage)

## 1.1 Scene Ledger: structured scene/beat extraction

**Problem.** Every visual deliverable (storyboards, comic panels, image
prompts, shot lists) needs the same thing first: a machine-readable breakdown
of the story into scenes with location, characters present, time of day,
mood, and the single key visual moment. Nothing produces this today; the
pipeline works from raw draft prose each time.

**Proposal.** Add one structured-output call at the end of the final-draft
pass (or as a pipeline step) that emits `pipelines/{run}/scenes.json`:

```json
{
  "scenes": [
    {
      "id": 1,
      "title": "The janitor finds the footprints",
      "location": "Hospital sub-basement corridor",
      "time": "3:00 AM",
      "characters": ["Marcus (janitor)"],
      "mood": "dread, fluorescent flicker",
      "key_visual": "A trail of muddy bare footprints ending at a sealed wall",
      "act": 1,
      "tension": 4
    }
  ]
}
```

Reuse the existing strict-JSON contract machinery from the Producer/editor
passes (parse → validate → retry once → fail closed). Every Tier 1–3 idea
below consumes this file, so it ships first.

**Touchpoints.** New `lib/scenes.py` (~150 lines: spec, prompt, validator),
one new pipeline step in `lib/pipeline.py`, `scenes.json` added to
`index.md`.

**Effort.** Small. **Dependencies.** None.

## 1.2 Visual Prompt Pack (image prompts as a pipeline artifact)

**Problem.** Most visual creatives already have an image tool they like
(Midjourney, Flux, SDXL, DALL·E). What they don't have is consistent,
story-faithful prompts. Generating *prompts* instead of *images* delivers 80%
of the value with zero new API keys, zero cost, and zero experimental-feature
risk.

**Proposal.** New pipeline asset directory `pipelines/{run}/visual/`:

- `prompts.md` — one image prompt per scene from `scenes.json`, each in two
  flavors: a natural-language prompt (DALL·E/Flux style) and a
  comma-separated tag prompt (SD style), plus a shared style suffix.
- `negative-prompts.md` — common negatives for the chosen style.
- Each prompt embeds the character/location descriptors from the Visual
  Bible (1.3) so scene 7 renders the same protagonist as scene 2.

Implemented as new `MarketingAssetSpec`-style entries — the spec/batch/retry
plumbing in `lib/pipeline.py` already handles parallelism and failure
manifests. Consider renaming the concept from "marketing" to "assets" while
in there (see 6.2).

**Touchpoints.** `lib/pipeline.py` (new specs), reads `scenes.json`.

**Effort.** Small. **Dependencies.** 1.1.

## 1.3 Visual Bible: character & location consistency sheets

**Problem.** Image generation across scenes falls apart without locked
descriptions: hair color drifts, the house changes architecture. The current
`character-sheet.md` is marketing copy, not a design reference.

**Proposal.** One structured call producing `pipelines/{run}/visual/bible.md`
(plus `bible.json` for machine reuse):

- Per character: physical description (age, build, hair, wardrobe, one
  distinguishing feature), a 15-word "prompt fragment" to paste into any
  image prompt, and an expression/pose note.
- Per location: architecture, palette, lighting, era, one signature detail.
- Global style block: genre-appropriate palette, film-stock/render style,
  aspect-ratio recommendation.

The mode system already knows atmosphere per genre
(`lib/story_state.py:_get_mode_guidance`) — feed that in as the style seed.

**Touchpoints.** `lib/scenes.py` or a sibling `lib/visual_bible.py`, one
pipeline step.

**Effort.** Small–medium. **Dependencies.** 1.1 (shares the scene/character
extraction).

## 1.4 Comic Script mode (`comic`)

**Problem.** Comic writers need panel-by-panel scripts (page → panel →
description / dialogue / SFX / caption), not flowing prose. Writers Room has
a mode system (`STORY_MODES` in `lib/personalities.py`) built for exactly
this kind of variant.

**Proposal.** Add a `comic` entry to `STORY_MODES`:

- Collaboration rounds work as today (writers pitch beats), but the
  final-draft pass formats output as a standard comic script: page count
  target, 3–6 panels per page, panel descriptions written *for an artist*
  (camera angle, composition, what's in frame), dialogue ≤ 25 words/balloon.
- Producer criteria shift to visual storytelling: "Can this panel be drawn?
  Does the page end on a turn?"
- Pipeline swaps prose-marketing assets for comic-native ones: character
  turnaround brief, page-by-page thumbnail prompts (via 1.2), pitch one-pager.

**Touchpoints.** `lib/personalities.py` (`STORY_MODES`, producer criteria),
`lib/final_draft.py` (format contract), mode card appears automatically in
`web/templates/index.html` (the mode grid is template-driven).

**Effort.** Medium. **Dependencies.** None hard; better with 1.1/1.2.

## 1.5 Storyboard mode / storyboard artifact

**Problem.** Filmmakers and animators need boards: numbered shots with
framing, camera movement, and action per shot.

**Proposal.** Two sizes — ship the small one first:

- **Small (artifact):** `pipelines/{run}/visual/storyboard.md` generated from
  `scenes.json` — each scene expands to 2–5 shots with shot type (WS/MS/CU),
  camera note, action line, and an image prompt reference. Pure pipeline
  step, works for every existing mode.
- **Large (mode):** a `storyboard` STORY_MODE where rounds *are* shots and
  the table debates coverage. Only build if the artifact version proves
  insufficient.

**Touchpoints.** `lib/pipeline.py` step reading `scenes.json`.

**Effort.** Small (artifact). **Dependencies.** 1.1.

## 1.6 Visual-discipline agents (built-in templates)

**Problem.** The current roster is all prose sensibility. Visual creatives
benefit from voices that argue for the image.

**Proposal.** Add `AGENT_TEMPLATES` entries in `lib/custom_agents.py` — no
core-roster change, users opt in:

- **Art Director** — palette, composition, visual motifs; pushes back on
  "unfilmable" beats.
- **Storyboard Artist** — thinks in shots and cuts; asks "what does the
  camera see?"
- **Cinematographer** — light, lens, movement; grounds mood in physical
  lighting.
- **Production Designer** — sets, props, era accuracy, signature details.

Also worth adding matching guidance so the Producer scores their
contributions on visual specificity rather than prose style.

**Touchpoints.** `lib/custom_agents.py` (`AGENT_TEMPLATES`), template picker
in `web/templates/agents.html` renders them automatically.

**Effort.** Small. **Dependencies.** None.

---

# Tier 2 — Actual image generation (experimental, gated like voice)

## 2.1 Image provider abstraction (`lib/images.py`)

**Problem.** Prompts are great; pictures are better. But provider APIs churn
and cost money, so this must be optional and fail soft — exactly the posture
`lib/voice.py` already models.

**Proposal.** Mirror the voice architecture:

- `lib/images.py` with an `ImageProvider` enum and a small abstraction:
  OpenRouter image-capable models first (one API key already required by the
  app), OpenAI Images second (key already optional for voice). No new
  dependency beyond what `requests`/existing HTTP usage covers.
- Disabled unless a capable key is present; UI labels it **Experimental**
  exactly like the voice toggle; every failure degrades to the prompt-pack
  file so the run never breaks.
- Cost guard: hard cap on images per run (default: cover + 1 per scene, max
  ~12), configurable via `RuntimeConfig`.

**Touchpoints.** New `lib/images.py`, `lib/config.py` (keys/caps), pipeline
step, `.env.example`.

**Effort.** Medium. **Dependencies.** 1.2 (prompts feed it), 1.3
(consistency fragments).

## 2.2 Generated cover art

**Problem.** `cover-brief.md` describes a cover no one renders.

**Proposal.** When image generation is enabled, feed `cover-brief.md` +
Visual Bible style block into one image call →
`pipelines/{run}/visual/cover.png`, linked from `index.md` and shown in the
brief HTML. This is the single highest-delight, lowest-volume image feature —
one image per run. Ship it as the pilot for 2.1.

**Effort.** Small once 2.1 exists.

## 2.3 Scene stills / storyboard frames

**Proposal.** One image per scene (respecting the run cap) saved as
`visual/scenes/scene-01.png` etc., recorded in the failures manifest on
error so `--retry-pipeline` regenerates only missed frames — the manifest
machinery already exists.

**Effort.** Small once 2.1 exists. **Dependencies.** 2.1, 1.1, 1.3.

## 2.4 Animatic (images + TTS → slideshow)

**Problem.** Stills + the existing experimental voice narration are 90% of an
animatic.

**Proposal.** Defer. When both 2.3 and voice are verified end-to-end, a
simple `ffmpeg` concat (system binary, invoked via `subprocess`, skipped with
a clear message when absent) can assemble scene stills + per-scene narration
into an MP4. Do not build a timeline editor; do not add a video library.
This is explicitly a stretch goal — flagged here so nobody builds it early.

**Effort.** Medium. **Dependencies.** 2.3, verified voice, user demand.

---

# Tier 3 — Web UI for visual work

## 3.1 Pipeline browser page

**Problem.** Pipeline output is a directory of files users must open in a
file manager. The web UI has no view of it.

**Proposal.** One new server-rendered page `/pipelines` +
`/pipelines/{run}`: list runs (directory scan), render `index.md` and each
artifact (markdown → HTML, images inline). Read-only, Jinja2 + existing CSS
panels, zero JS beyond what exists. This makes every Tier 1–2 artifact
visible without leaving the studio.

**Touchpoints.** `web/app.py` (two GET routes), one template, small CSS
addition within the candlelight palette.

**Effort.** Small–medium. **Dependencies.** None (immediately useful for
existing marketing artifacts).

## 3.2 Inline visuals in the live session feed

**Proposal.** When image generation is on, push an `image_ready` WebSocket
event as covers/stills complete; `web/static/js/app.js` appends a thumbnail
card to the feed. Reuse the existing buffered-event replay so reconnects
don't lose images.

**Touchpoints.** `lib/session.py` (`SessionEvent`), `web/app.py` event relay,
`app.js` renderer.

**Effort.** Small. **Dependencies.** 2.1+.

## 3.3 Visual Bible editor

**Proposal.** Defer. Editing `bible.json` in the UI is a nice-to-have; a
visual creative can edit the markdown file directly. Revisit only if users
ask.

---

# Tier 4 — Export & handoff

## 4.1 Pitch package (single self-contained HTML)

**Problem.** Visual creatives pitch: they need one shareable artifact —
logline, cover, character sheets, three best boards, style block.

**Proposal.** A `pitch.html` pipeline step assembling existing artifacts
into one self-contained HTML file (inline CSS, base64 images) — the brief
HTML generator (`lib/session_briefing.py`) already proves this pattern.
Printable to PDF via the browser; do **not** add a PDF library.

**Effort.** Small–medium. **Dependencies.** Tier 1; images optional.

## 4.2 Standard-format exports

**Proposal.** Plain-text exporters from the final draft / scene ledger:
Fountain (screenplay — it's just formatted plain text, stdlib only) and a
CSV shot list (stdlib `csv`) for import into production tools. Both are
small pure functions in `lib/`, exposed as CLI flags alongside
`--run-pipeline`.

**Effort.** Small each. **Dependencies.** 1.1 for shot list.

---

# Tier 5 — Deferred / explicitly rejected

| Idea | Verdict | Why |
|---|---|---|
| Canvas/node-based board editor | **Rejected** | Requires a JS framework; violates repo rules. Files + browser rendering suffice. |
| User accounts / cloud gallery | **Rejected** | Repo rule. File-based stays. |
| Local Stable Diffusion runner | **Deferred** | Heavy dependency; hosted APIs behind 2.1 cover it. |
| Video generation (Sora-class) | **Deferred** | Cost/instability; animatic (2.4) is the ceiling for now. |
| Style-transfer of user-uploaded art | **Deferred** | Upload handling + rights questions; revisit with real demand. |
| Full storyboard STORY_MODE | **Deferred** | Ship the storyboard artifact (1.5 small) first; upgrade only if it falls short. |

---

# Suggested build order

| Phase | Items | Outcome |
|---|---|---|
| 1 | 1.1 Scene Ledger → 1.2 Prompt Pack → 1.3 Visual Bible | Every run yields image-ready, consistent prompts. No new keys, no cost. |
| 2 | 1.6 Visual agents → 1.4 Comic mode → 1.5 Storyboard artifact | New creative surfaces for comic/film work. |
| 3 | 3.1 Pipeline browser → 4.1 Pitch package → 4.2 Exports | Artifacts become visible and shareable. |
| 4 | 2.1 Image abstraction → 2.2 Cover → 2.3 Stills → 3.2 Feed images | Real images, experimental-gated, cost-capped. |
| 5 | 2.4 Animatic | Only after voice + images verified and demanded. |

Rule of thumb baked into the ordering: **structured data before prompts,
prompts before pixels, pixels before motion.** Each phase is independently
shippable and each later phase degrades gracefully to the one before it.

---

# Cross-cutting notes

- **Testing.** Each new pipeline step gets the same treatment as existing
  ones: a spec-level unit test with a faked model response (see
  `tests/test_pipeline.py`), plus JSON-contract validation tests for
  `scenes.json` and `bible.json`. Image calls are mocked; no test hits a
  paid API.
- **Failure posture.** Everything visual inherits the pipeline's existing
  fail-soft contract: failures land in `.failures.json`, `index.md` marks
  `PENDING`, `--retry-pipeline` heals. No visual feature may fail a run.
- **Docs.** README gains a "Visual pipeline" section per phase; PIPELINE.md
  table gains a "Visual Assets" column when Phase 1 lands.
- **Change impact.** Trace imports and call sites before touching
  `lib/pipeline.py` and `lib/session.py` (both are hubs), then run the focused
  pipeline/session tests and review the diff after each phase.
