# BrucePingüin · Automated YouTube Shorts

A bot that plans, edits and publishes YouTube Shorts about video games and geek culture, three times a day, with no
manual work and no paid services. It runs the Spanish-language channel [@BrucePingüin](https://www.youtube.com/@BrucePing%C3%BCin).

## Results (Nov 2026, previous version of the pipeline)

- **83 videos** published · **[TOTAL] views**
- Median of **1,478 views** per video · best video: **5,495**
- **67 %** average retention · **48 %** of viewers keep watching past the first second

## How it works

1. **Plan:** picks a format (guess the game, player-count duels, emoji quizzes, free games, deals, games for old PCs...)
   using the channel's past results. A paid game being given away always goes first.
2. **Collect:** real data from Steam and the Epic Games Store: players online, review scores, prices and requirements.
3. **Cut:** downloads each game's official trailer, scores every window by motion, contrast and colour, and uses OCR to
   reject logos, title cards and subtitles. In the quizzes it also rejects clips that show the game's name.
4. **Produce:** draws every frame with Pillow (one process per scene), adds a native Spanish voice, sound effects and
   music, and encodes a 1080x1920 video with FFmpeg.
5. **Check and publish:** a final check (length, sound, black frames) and a scheduled upload to YouTube
   (18:30, 23:00 and 02:30 UTC). If a format fails, it tries another one.
6. **Learn:** views and retention are saved to PostgreSQL and influence what the bot picks next.

No generative AI is involved: scripts are templates filled with real data, so there is nothing to make up.

It runs on GitHub Actions every 3 hours. Each run checks whether a publishing slot is free and only makes a video
if one is, so the channel still gets 3 videos a day when GitHub runs late or skips a run.

## Performance

- **1 to 2 minutes** per video on a desktop PC, from planning to the finished file (15-30 s of that is rendering).
- Only the trailer segments that are needed are downloaded in full quality; the analysis uses the 360p version.

## Stack

Python 3.13 · Steam and Epic Games Store public endpoints · SteamSpy · Edge-TTS · Pillow · NumPy · RapidOCR · FFmpeg ·
YouTube Data & Analytics APIs · PostgreSQL (Neon) · GitHub Actions

## Project structure

```
main.py          Entry point
bot/shorts/      The current pipeline: formats, data sources, clips, scenes, audio, rendering
bot/             YouTube, database, scheduling (and the previous LLM-based pipeline, no longer used)
migraciones/     SQL schema
scripts/         One-off tools (OAuth token, data migration)
assets/          Fonts, mascot, emoji art, music and sound effects
docs/            Design decisions (in Spanish)
```

## Running it

```bash
pip install -r requirements.txt
python main.py --no-subir       # make a video without uploading it
python main.py --no-subir --formato emojis   # try one format
python main.py --stats          # update and show channel stats
python main.py                  # make and schedule the next video
```

Copy `.env.example` to `.env` and fill in `DATABASE_URL`, then create the YouTube OAuth token
with `python scripts/obtener_token.py`. No secrets live in the code: on GitHub Actions they come from the
repository's Actions secrets (`DATABASE_URL`, `YOUTUBE_TOKEN`).

## Next steps

- Add `pytest` tests for the scheduler and the clip selection.
- A small dashboard to explore the stats.

## Credits and media

- **Video** comes from the official trailers and screenshots on each game's Steam page, without their audio. They belong
  to their respective owners.
- **Emoji art** is Noto Emoji (SIL Open Font License).
- **Music and sound effects** are royalty-free, and tracks that require attribution are credited in each video's
  description.
- **Fonts** use the SIL Open Font License.

## How it was built

Designed by me and built with the help of AI coding assistants: I defined the architecture and the
publishing strategy, and reviewed, tested and iterated on the code.