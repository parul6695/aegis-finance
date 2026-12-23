# Demo video pipeline

Rebuilds the demo video (about 86 seconds, with voiceover) from scratch, using the bundled sample data only.
Re-run it after any UI change; each run costs a few cents of API usage.

## One-time setup

```bash
brew install vhs ffmpeg                                         # terminal recorder + encoder
uv run --no-config --with playwright playwright install ffmpeg  # Playwright's video codec
```

You also need a logged-in `claude` CLI (for shot 2) and Google Chrome (for shot 3).

## Build (run from `aegis-finance/`)

```bash
# Shot 3: the Observability tab (start the app in demo mode first)
uv run --no-config python scripts/run_app.py --demo &
uv run --no-config --with playwright python marketing/video/pipeline/record_dashboard.py

# Shot 2: Aegis inside Claude Code
marketing/video/pipeline/record_claude.sh

# Tour clips: statement import, safeguards, chat app, retraining (starts the app itself)
marketing/video/pipeline/record_features.sh

# Voiceover: AI voice from the script in narration.py (or use your own, see below)
uv run --no-config python marketing/video/pipeline/voiceover.py

# Assemble: cards + clips + voice + captions -> 16:9, 4:5, GIF, SRT
uv run --no-config --with pillow python marketing/video/pipeline/build_video.py
```

The outputs go to `marketing/video/out/` (git-ignored):

| File | Use |
|---|---|
| `aegis-demo-16x9.mp4` | Landing page (copied to `site/assets/` automatically), GitHub release, YouTube |
| `aegis-demo-4x5.mp4` | LinkedIn feed: captions above the video, brand below |
| `aegis-demo.gif` | README: 8 seconds of Claude's answer |
| `captions.srt` | Upload with the video (LinkedIn → Add captions) |

## Voice

The script is `narration.py`: each line is spoken and shown as its caption, so the two always
match. If a line runs longer than its clip, the picture holds until it ends.

- **AI voice (default):** `voiceover.py` sends only the script text to OpenAI. OpenAI's usage
  policy asks you to tell listeners the voice is AI-generated, so say so in the post.
- **Your own voice:** record each line in Voice Memos and save it as
  `marketing/video/voice/01-hook.m4a` and so on (names are in `narration.py`), then rebuild.
  Your recordings win over the AI ones.

## How privacy is kept

- **Only sample data.** The dashboard recorder exits if the app isn't in demo mode, and
  Claude Code is started with only `aegis-demo` and none of your plugins or settings. The
  recorder stops if any other tool shows up on screen.
- **No account details.** Claude Code's startup banner shows the account plan and any
  organisation announcement. The terminal is recorded 370 px taller than 1080 and that top
  strip is cropped away; the conversation scrolls up into the visible area.
- **No personal paths.** The shell runs in `/tmp/aegis-demo` and `/tmp/aegis-tour` with a plain `$` prompt.

Still watch the result once before posting: Claude's answer varies between runs.

## Tuning

- `narration.py`: the words, and when each line may start.
- `build_video.py`: `timeline()` sets the clips and which parts are sped up (labelled on screen);
  `make_cards()` draws the title and end cards and the site's link preview (`og.png`).
- `claude.tape`: font size, theme and the question. If the banner ever shows, raise
  `Set Height` and the crop in `record_claude.sh` by the same amount.
