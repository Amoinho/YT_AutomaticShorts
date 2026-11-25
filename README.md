# BrucePingüin · Automated YouTube Shorts with grounded AI

An end-to-end pipeline that researches, writes, fact-checks, edits and publishes YouTube Shorts about comics and
video games, three times a day, with no human in the loop. It runs on
[**@BrucePingüin**](https://www.youtube.com/@BrucePing%C3%BCin), a Spanish-language channel for a Latin American audience.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=githubactions&logoColor=white)
![LLM](https://img.shields.io/badge/LLM-gpt--oss_on_Groq-F55036)

| | |
|---|---|
| Videos published by the bot | **75** (since 30 Oct 2026) |
| Total views | **112,680** · median **1,470** per video · best **4,040** |
| Viewers who don't swipe away at the start | **45.5 %** on average |
| Average share of each video watched | **69 %** |

*Figures from the project's own database, 25 Nov 2026.*

---

## Why this project is interesting

Generating a script with an LLM is easy. Making it **true**, **watchable** and **reliable every day** is the actual work:

1. **The model invents facts.** Without grounding, it produced lines like *"Iron Man turned into a giant toaster"*,
   with no number or name that would give the error away. The bot now refuses to publish anything it can't trace
   back to a source sentence.
2. **Decisions come from measured data.** Model choice, reasoning effort, video length and formats were picked by
   comparing alternatives on quality, cost and the channel's real analytics.
3. **It has to run unattended.** GitHub Actions starts scheduled jobs hours late and sometimes skips them. The
   pipeline is designed so that this doesn't matter.

---

## Architecture

```mermaid
flowchart LR
    subgraph Plan
        A[Channel analytics<br/>YouTube Data + Analytics API] --> P[Planner<br/>topic · format · A/B variants]
        W[Wikipedia pageviews<br/>trend detection] --> P
    end
    subgraph Write
        P --> C[Wikipedia article<br/>relevant sections]
        C --> G[Script generation<br/>gpt-oss-120b · strict JSON]
        G --> V{Fact-check<br/>local + LLM verifier}
        V -- unsupported --> G
    end
    subgraph Produce
        V -- verified --> T[Voice<br/>Edge-TTS + FFmpeg]
        V --> I[Images<br/>search + scoring]
        T --> M[Edit & render<br/>MoviePy]
        I --> M
    end
    M --> Y[YouTube upload<br/>scheduled publish time]
    Y --> D[(PostgreSQL<br/>Neon)]
    D --> A
```

The loop closes: every video's views and retention go back into the database and change what the planner picks next.

---

## The AI integration

### What problem it solves

Turn a topic ("Venom", "GTA VI") into a Short-length script in natural Latin American Spanish: one hook, 5–8 scenes
and a closing question. Every claim must be **true**, the hook must be **strong**, and the result must fit a
strict structure that the video editor can consume.

### How it works

| Step | Implementation |
|---|---|
| Grounding | The relevant sections of the Wikipedia article for the topic and chosen format, about 7,000 characters, go into the prompt. |
| Structured output | Groq's JSON-schema mode. The schema forces the model to write the **source quote first** and the scene text after it. |
| Several hooks | The model writes 3 alternative hooks; a second pass scores them and keeps the best one that is backed by the data. |
| Rate limits | It handles Groq's tokens-per-minute limits (wait and retry) and falls back to a smaller model for verification. |

### How the answers are validated

Five layers, from cheapest to most expensive:

1. **Source in the prompt.** The model writes from real data, not from memory.
2. **Mandatory quote per scene.** Each scene carries the exact sentence it is based on. This was the single change
   that improved scripts the most.
3. **Deterministic checks, no LLM involved:**
   - numbers that don't appear in the source (for example, a made-up "81 million copies sold");
   - quotes that don't actually exist in the article;
   - proper names that were translated or mistyped (fuzzy matching).
4. **LLM verifier.** A second call checks scene by scene that each scene is supported by its quote, and scores the hooks.
5. **Fail closed.** Unsupported middle scenes are dropped. If too little survives, the bot retries or switches to a
   safer format. **It never publishes an unverified script.**

Formats that need something specific (records, alternate versions, game lore) are turned off for a topic when
Wikipedia doesn't document it, instead of letting the model fill the gap.

### Choosing between alternatives

| Decision | Evidence |
|---|---|
| `gpt-oss-120b` for writing, `gpt-oss-20b` for verification fallback | Each Groq model has its own rate limit. The small model is good enough to compare a sentence with its quote. |
| Dropped `qwen3.8-27b` | It hallucinated more and only allows about 1,000 output tokens per minute. |
| Reasoning effort `low` | `medium` cost about 3,000 extra tokens per script with no measurable quality gain. |
| No `minItems` / `maxItems` in the schema | Groq only validates them after generating and returns a 400 error, which means a wasted paid call. The scene count is enforced locally instead. |

Full reasoning and data: [`docs/decisiones.md`](docs/decisiones.md) (in Spanish).

---

## Learning from real data

- **Choosing the right metric.** Across the channel, the share of viewers who keep watching in the first seconds
  (YouTube's `engagedViews / views`) predicts views far better than average watch percentage (r = 0.49 vs 0.03).
  Both views and that early-retention rate feed the ranking of topics and formats.
- **Continuous A/B testing.** Every video randomly gets a variant for script length, call to action and the loop
  ending. Results are stored per video, and the variants that perform better are chosen more often over time.
- **Trend detection.** The last 4 days of Wikipedia pageviews are compared with the median of the previous 7 weeks.
  It caught the GTA VI spike (×4.4) six days before release, with no manual trend list.
- **Exploration.** 15 % of videos ignore the statistics on purpose, so the bot keeps testing new options instead of
  only repeating what already works.

---

## Reliability: three videos a day, on time

GitHub Actions cron jobs started **3 to 9 hours late** and some runs were skipped entirely. The result was days with
2 videos, days with 4, and many published in the middle of the night for the audience.

The fix (`bot/calendario.py`):

- The workflow runs every 3 hours. A quick check that installs only the Postgres driver looks for a free publishing
  slot in the next 24 hours.
- If there is one, the bot builds a video and uploads it as **private with a `publishAt` time**. YouTube publishes
  it exactly on time, however late GitHub was.
- If a run fails or never starts, the next one fills the gap.

A 30-day simulation with random delays, 20 % skipped runs and 10 % bot failures produced **exactly 3 videos every
day, with no missed or duplicated slots**.

---

## Data layer

State used to live in a text file and two JSON files that the workflow committed back to the repo. It now lives in
**PostgreSQL on Neon**:

| Table | Contents |
|---|---|
| `videos` | One row per video: topic, format, series, scheduled time, A/B variants (`JSONB`) |
| `escenas` | Script scenes, in order |
| `estadisticas` | Latest views, likes, early retention and retention curve |
| `visitas_diarias` | Daily view counts per video (time series) |
| `estado` | JSON documents the bot keeps between runs, such as Wikipedia demand |

- **Versioned migrations** live in [`migraciones/`](migraciones) and are applied automatically on startup.
- **A video and its scenes are saved in one transaction**: either everything is written or nothing is.
- **One connection per operation**, using the direct (non-pooled) endpoint. Neon suspends the database after
  5 minutes of inactivity, which is shorter than a render.
- **The migration was verified field by field**: 74 videos, 450 scenes and 73 stats records were checked against the
  original files before committing.
- **Views for analysis** such as `guiones` (full script plus results) and `rendimiento_formatos` (median views by
  format).

---

## Project structure

```
main.py                    Entry point (CLI) that runs the whole pipeline
bot/
├── config.py              Settings, models, paths
├── db.py                  PostgreSQL connection + migrations
├── historial.py           Video history and stats
├── calendario.py          Publishing slots
├── planificacion.py       Topic / format / variant selection
├── catalogo/              Characters, games, formats (static data)
├── investigacion/         Wikipedia content and demand/trends
├── guion/                 Prompts, LLM client, normalisation, generation + verification
├── media/                 Voice (TTS), images, music
├── video/                 Subtitles, effects, mascot, final edit
└── youtube/               Auth, analytics, upload
migraciones/               SQL schema, versioned
scripts/                   One-off tools (OAuth token, mascot drawing, data migration)
assets/                    Fonts, mascot sprites, royalty-free music and SFX
docs/decisiones.md         Design decisions and the data behind them
```

Each module only depends on lower layers. Static data (`config`, `catalogo`) imports nothing from the bot, and
`main.py` is the only place where everything is wired together.

---

## Running it

```bash
pip install -r requirements.txt

python main.py --solo-guion                 # research + write + verify a script only
python main.py --guion cache/ultimo_guion.json --no-subir   # render a saved script, no tokens used
python main.py --no-subir                   # full video, not uploaded
python main.py --tema "Batman" --formato versus --no-subir  # force a topic/format
python main.py --stats                      # refresh analytics and print what works
python main.py                              # produce and schedule the next video
python main.py -v                           # verbose logging
```

You need a Groq API key, a YouTube OAuth token (`python scripts/obtener_token.py`) and a `DATABASE_URL`.

**Stack:** Python 3.11 · Groq (`gpt-oss-120b` / `gpt-oss-20b`) · Edge-TTS · FFmpeg · MoviePy · Pillow ·
Wikipedia API · YouTube Data & Analytics APIs · PostgreSQL (Neon, `psycopg` 3) · GitHub Actions

---

## Known limitations and next steps

Written down on purpose: these are the honest gaps.

- **Secrets are in the private repo** (API key, OAuth token, database URL). Next step: move them to GitHub Actions
  secrets and rotate the exposed credentials.
- **No automated test suite yet.** The work so far was checked with scripted integration runs (a full render, the
  data migration check, the scheduler simulation). Next: `pytest` for the scheduler and the fact-checking rules,
  running in CI against a Postgres service container.
- **Some broad `except Exception` blocks** keep the bot running but can hide errors. They should catch specific
  exceptions and log them.
- **Edge-TTS rate-limits some networks**, so local runs can fail at the voice step while CI works fine.
- **Planned: a TypeScript dashboard** (Node API + React) on top of the same database, to explore the analytics.

---

## How it was built

Developed with AI coding assistants. Architecture, prompts, evaluation and every design decision are mine: I tested
the alternatives, measured the results and reviewed the generated code. The decision log records why each choice
was made.

Music and sound effects are royalty-free; tracks that require attribution (CC BY 4.0) are credited in the video
description. Fonts are under the SIL Open Font License (see `assets/fuentes/`).
