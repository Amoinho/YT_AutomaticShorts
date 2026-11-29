# BrucePingüin · Automated YouTube Shorts

A bot that writes, fact-checks, edits and publishes YouTube Shorts about comics and video games, three times a day,
with no manual work. It runs the Spanish-language channel [@BrucePingüin](https://www.youtube.com/@BrucePing%C3%BCin).

## Results (Nov 2026)

- **83 videos** published · **[TOTAL] views**
- Median of **1,478 views** per video · best video: **5,495**
- **67 %** average retention · **48 %** of viewers keep watching past the first second

## How it works

1. **Plan:** picks a character or game and a format, using the channel's past results and Wikipedia trends.
2. **Write:** an LLM (`gpt-oss-120b` on Groq) writes the script from the topic's Wikipedia article.
3. **Fact-check:** every scene must quote the sentence it comes from. Numbers, names and quotes are checked against
   the source, and a second LLM call verifies each scene. Anything unsupported is dropped, and if too little is left
   the script is rejected.
4. **Produce:** voice (Edge-TTS), images, subtitles and music are combined into a vertical video (MoviePy + FFmpeg).
5. **Publish:** the video is uploaded to YouTube with a scheduled time (18:30, 23:00 and 02:30 UTC).
6. **Learn:** views and retention are saved to PostgreSQL and influence what the bot picks next.

It runs on GitHub Actions every 3 hours. Each run checks whether a publishing slot is free and only makes a video
if one is, so the channel still gets 3 videos a day when GitHub runs late or skips a run.

## Performance

- **~2.5 minutes** per video, from planning to upload (about 50 s of that is rendering).
- **~8,000 LLM tokens** per video: script generation plus the fact-checking pass.
- Voices are generated in parallel, and if the main model hits its rate limit a fallback model takes over.

## Stack

Python 3.11 · Groq API · Wikipedia API · Edge-TTS · MoviePy · FFmpeg · YouTube Data & Analytics APIs ·
PostgreSQL (Neon) · GitHub Actions

## Project structure

```
main.py          Entry point
bot/             The bot: planning, script, media, video, YouTube, database
migraciones/     SQL schema
scripts/         One-off tools (OAuth token, data migration)
assets/          Fonts, mascot, music and sound effects
docs/            Design decisions (in Spanish)
```

## Running it

```bash
pip install -r requirements.txt
python main.py --no-subir       # make a video without uploading it
python main.py --solo-guion     # only write and check a script
python main.py --stats          # update and show channel stats
python main.py                  # make and schedule the next video
```

Copy `.env.example` to `.env` and fill in your Groq API key and `DATABASE_URL`, then create the YouTube OAuth token
with `python scripts/obtener_token.py`. No secrets live in the code: on GitHub Actions they come from the
repository's Actions secrets (`GROQ_API_KEY`, `DATABASE_URL`, `YOUTUBE_TOKEN`).

## Next steps

- Add `pytest` tests for the scheduler and the fact-checking.
- A small dashboard to explore the stats.

## Credits and media

- **Images** are found through DuckDuckGo image search and ranked to prefer official artwork, filtering out stock
  photos and merchandise. If no suitable image is found, one is generated with AI (Pollinations). Characters and
  artwork belong to their respective owners.
- **Music and sound effects** are royalty-free, and tracks that require attribution are credited in each video's
  description.
- **Fonts** use the SIL Open Font License.

## How it was built

Designed by me and built with the help of AI coding assistants: I defined the architecture, the fact-checking
approach and the publishing strategy, and reviewed, tested and iterated on the code.