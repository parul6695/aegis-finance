"""Assemble the feature video from generated cards and recorded clips.

    uv run --no-config --with pillow python marketing/video/pipeline/build_video.py

Inputs (record them first, see pipeline/README.md):
    out/clips/shot2.mp4, shot3.webm                  record_claude.sh, record_dashboard.py
    out/clips/terminal.mp4, alerts.mp4, chat.webm, review.webm   record_features.sh
    out/voice/*.wav                                  voiceover.py, or your own in voice/

Outputs in marketing/video/out/:
    aegis-demo-16x9.mp4   landing page, GitHub, YouTube (1920x1080)
    aegis-demo-4x5.mp4    LinkedIn feed (1080x1350): captions above, brand below
    aegis-demo.gif        short loop of the answer, for the README
    captions.srt          same timings as the burned-in captions, for upload

Needs ffmpeg on PATH (brew install ffmpeg). Captions are drawn with Pillow and
overlaid as images, so ffmpeg does not need libass/freetype.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from narration import LINES
from PIL import Image, ImageDraw, ImageFont

VIDEO = Path(__file__).resolve().parents[1]
CLIPS = VIDEO / "out" / "clips"
OUT = VIDEO / "out"
FPS = 30
BG = (13, 17, 28)          # matches the title/end cards
ACCENT = (59, 130, 246)
ICON = VIDEO.parents[1] / "site" / "assets" / "icon.png"
FONT = "/System/Library/Fonts/HelveticaNeue.ttc"

# --- Timeline -------------------------------------------------------------------
# Shortest length of each still; every segment grows if its narration needs longer.
TITLE_S, DIFF_S, HOOD_S, END_S = 4.0, 7.0, 7.0, 5.0
ORDER = ("title", "import", "claude", "alerts", "guard", "dash", "review", "diff", "hood", "end")
CHIPS = {"import": "1  Import", "claude": "2  Ask Claude", "alerts": "3  Alerts",
         "guard": "4  Safeguards", "dash": "5  Self-checks", "review": "6  Learns from you"}
CARDS = ("title", "diff", "hood", "end")   # carry their own words, so no burned-in captions
TYPED = 5.0                        # the question to Claude has been sent by now
GUARD_AT = 9.0                     # terminal.mp4: import before this, safeguards after
REVIEW_CROP = "crop=1536:864:192:210,"


def timeline() -> dict[str, tuple[Path, list[tuple], str]]:
    """segment -> (clip, [(start, end, speed)], crop). Waits are sped up, and labelled.

    Negative times count from the end. The last piece is always the result, at real speed.
    """
    t = json.loads((CLIPS / "app_times.json").read_text())
    answer = answer_time(CLIPS / "shot2.mp4")
    review = t["review"]
    return {
        "import": (CLIPS / "terminal.mp4", [(0.0, GUARD_AT, 1.0)], ""),
        "claude": (CLIPS / "shot2.mp4", [(1.0, TYPED, 1.0), (TYPED, answer, 3.0), (answer, None, 1.0)], ""),
        "alerts": (CLIPS / "alerts.mp4", [(0.0, None, 1.0)], ""),
        "guard": (CLIPS / "terminal.mp4", [(GUARD_AT, None, 1.0)], ""),
        "dash": (CLIPS / "shot3.webm", [(1.0, 3.6, 1.0), (3.6, -7.7, 3.0), (-7.7, None, 1.0)], ""),
        "review": (CLIPS / "review.webm", [(review["start"], review["done"], 1.0), (review["done"], None, 1.0)], REVIEW_CROP),
    }


GAP, TAIL, HOLD = 0.35, 0.7, 1.2      # silence between lines / after a segment's last line


def ff(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def answer_time(path: Path) -> float:
    """When Claude's answer fills the screen: the last big change in the recording."""
    out = subprocess.run(["ffmpeg", "-i", str(path), "-vf", "select='gt(scene,0.01)',showinfo", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    return max(float(t) for t in re.findall(r"pts_time:([\d.]+)", out))


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size, index=1 if bold else 0)


# --- Segments -------------------------------------------------------------------
NORM = f"fps={FPS},scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,format=yuv420p"
ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-an"]
ENC_AV = [*ENC[:-1], "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k"]


def finish(src: Path, seconds: float, dest: Path, chip: Path | None = None) -> None:
    """Hold the last frame until `seconds`, add the section chip, and fade in and out."""
    chain = f"[0:v]tpad=stop_mode=clone:stop_duration=60,trim=duration={seconds:.3f}[v]"
    chain += ";[v][1:v]overlay=0:0[c]" if chip else ";[v]null[c]"
    chain += f";[c]fade=t=in:st=0:d=0.3,fade=t=out:st={seconds - 0.4:.3f}:d=0.4,{NORM}"
    ff("-i", str(src), *(["-i", str(chip)] if chip else []), "-filter_complex", chain,
       *ENC, "-t", f"{seconds:.3f}", str(dest))


def still(png: Path, dest: Path) -> None:
    ff("-loop", "1", "-t", "1", "-i", str(png), "-vf", NORM, *ENC, str(dest))


def clip(src: Path, pieces: list[tuple], dest: Path, tmp: Path, crop: str = "") -> None:
    """Join (start, end, speed) pieces of a recording; sped-up pieces are labelled."""
    parts, length = [], duration(src)
    for i, (a, b, speed) in enumerate(pieces):
        a = a + length if a < 0 else a
        b = b + length if b and b < 0 else b
        part = tmp / f"{dest.stem}_{i}.mp4"
        trim = ["-ss", str(a)] + (["-to", str(b)] if b else [])
        args = [*trim, "-i", str(src)]
        chain = f"[0:v]setpts=(PTS-STARTPTS)/{speed},{crop}{NORM}"
        if speed > 1:
            speed_label(f"{speed:g}x speed", tmp / "speed.png")
            args += ["-i", str(tmp / "speed.png")]
            chain += "[v];[v][1:v]overlay=0:0,format=yuv420p"
        ff(*args, "-filter_complex", chain, *ENC, str(part))
        parts.append(part)
    concat(parts, dest)


# --- Narration ------------------------------------------------------------------
def voice_file(name: str) -> Path:
    for p in [*(VIDEO / "voice" / f"{name}.{e}" for e in ("m4a", "wav", "mp3")), OUT / "voice" / f"{name}.wav"]:
        if p.exists():
            return p
    raise SystemExit(f"No narration for {name}. Run pipeline/voiceover.py first.")


def trimmed_voice(tmp: Path) -> dict[str, Path]:
    """Cut the silence around each line and bring them all to the same loudness."""
    cut = "silenceremove=start_periods=1:start_threshold=-45dB"
    out = {}
    for name, *_ in LINES:
        out[name] = tmp / f"{name}.wav"
        ff("-i", str(voice_file(name)), "-af", f"{cut},areverse,{cut},areverse,loudnorm=I=-16:TP=-1.5",
           "-ar", "48000", "-ac", "1", str(out[name]))
    return out


def concat(parts: list[Path], dest: Path) -> None:
    lst = dest.with_suffix(".txt")
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dest))


# --- Cards and captions ---------------------------------------------------------
def card(path: Path, rows: list[tuple[str, int, bool, tuple[int, int, int], int]]) -> None:
    """1920x1080 card: icon, then centred rows of (text, size, bold, colour, gap above)."""
    img = Image.new("RGB", (1920, 1080), BG)
    d = ImageDraw.Draw(img)
    total = 168 + sum(size + gap for _, size, _, _, gap in rows)
    y = (1080 - total) // 2
    icon = Image.open(ICON).convert("RGBA").resize((168, 168))
    img.paste(icon, (876, y), icon)
    y += 168
    for text, size, bold, colour, gap in rows:
        y += gap
        d.text((960, y), text, font=font(size, bold), fill=colour, anchor="ma")
        y += size
    img.save(path)


def make_cards() -> None:
    white, grey = (248, 250, 252), (170, 176, 190)
    title = [("Ask Claude where your money goes.", 84, True, white, 64),
             ("See spending, catch price hikes, and check the accuracy yourself.", 44, False, grey, 36),
             ("No bank login needed. Your statement files stay on your computer.", 44, False, ACCENT, 56)]
    card(ICON.with_name("og.png"), title)  # link preview for the site
    card(VIDEO / "01-title.png", [
        ("Can't I just upload my", 84, True, white, 56),
        ("bank statement to Claude?", 84, True, white, 16),
        ("For one question, yes. Aegis is for everything after that.", 46, False, ACCENT, 56)])
    list_card(VIDEO / "02-diff.png", "Rarely found together", [
        ("Alerts", "New duplicates and price increases, sent once"),
        ("Private", "Files stay on your computer. No bank login needed"),
        ("Checkable", "Test its accuracy yourself, on your own data"),
        ("Learns", "Your corrections retrain it"),
        ("Guarded", "Flags hidden instructions aimed at the AI"),
        ("Open", "Works in Claude, Cursor and other assistants")])
    card(VIDEO / "04-end.png", [
        ("Aegis", 100, True, white, 56),
        ("The money assistant that shows its work", 50, True, white, 36),
        ("Open source. Built by Parul Gupta.", 44, False, grey, 52),
        ("Message me to try it or collaborate", 44, False, ACCENT, 24)])
    list_card(VIDEO / "03-hood.png", "Under the hood", [
        ("MCP server", "Read-only tools, with typed results"),
        ("Chat app", "Shows which tools it used for each answer"),
        ("Semantic search", "Finds transactions by meaning (RAG, Chroma)"),
        ("Agent crew", "Analyst, critic, notifier, plus a check on every total"),
        ("Model routing", "Rules first, an optional small ML model, LLM last"),
        ("Evaluation", "Accuracy, groundedness, a second-model judge, drift"),
        ("Tracing", "OpenTelemetry: tokens, cost and latency, never your data"),
        ("Bank sync", "Optional, with your own Sophtron account")])


def list_card(path: Path, heading: str, rows: list[tuple[str, str]]) -> None:
    """Heading, then name / description rows spread over the card."""
    white, grey = (248, 250, 252), (170, 176, 190)
    step = min(128, 800 // len(rows))
    img = Image.new("RGB", (1920, 1080), BG)
    d = ImageDraw.Draw(img)
    d.text((150, 110), heading, font=font(72), fill=white)
    for i, (name, text) in enumerate(rows):
        y = 258 + i * step
        d.line((150, y - 26, 1770, y - 26), fill=(38, 46, 66), width=2)
        d.text((150, y), name, font=font(44), fill=ACCENT)
        d.text((580, y + 2), text, font=font(42, bold=False), fill=grey)
    img.save(path)


def chip_overlay(text: str, path: Path) -> None:
    """Section label, bottom right."""
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = d.textlength(text, font=font(36))
    d.rounded_rectangle((1880 - w - 56, 972, 1880, 1040), radius=34, fill=(8, 10, 18, 235), outline=(*ACCENT, 255), width=3)
    d.text((1880 - 28 - w / 2, 1006), text, font=font(36), fill="white", anchor="mm")
    img.save(path)


def speed_label(text: str, path: Path) -> None:
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = d.textlength(text, font=font(34))
    d.rounded_rectangle((1880 - w - 48, 890, 1880, 950), radius=30, fill=(*ACCENT, 255))
    d.text((1880 - 24 - w / 2, 920), text, font=font(34), fill="white", anchor="mm")
    img.save(path)


def caption_overlay(text: str, path: Path, top: bool = False) -> None:
    """1920x1080 transparent PNG: centred lower-third caption in a dark pill."""
    img = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = font(46)
    box = d.multiline_textbbox((0, 0), text, font=f, spacing=12, align="center")
    w, h = box[2] - box[0], box[3] - box[1]
    pad_x, pad_y = 44, 26
    x0, y1 = (1920 - w) // 2 - pad_x, 1040
    y0 = y1 - h - 2 * pad_y
    if top:  # the result is at the bottom of this clip
        y0, y1 = 30, 30 + h + 2 * pad_y
    d.rounded_rectangle((x0, y0, x0 + w + 2 * pad_x, y1), radius=22, fill=(8, 10, 18, 225))
    d.multiline_text((x0 + pad_x - box[0], y0 + pad_y - box[1]), text, font=f, fill="white",
                     spacing=12, align="center")
    img.save(path)


def band(text: str, path: Path, size=(1080, 371)) -> None:
    """Solid band for the 4:5 layout: caption text centred, large enough for a phone."""
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img)
    f = font(50)
    box = d.multiline_textbbox((0, 0), text, font=f, spacing=14, align="center")
    w, h = box[2] - box[0], box[3] - box[1]
    if w > size[0] - 80:  # long line: shrink to fit
        f = font(int(50 * (size[0] - 80) / w))
        box = d.multiline_textbbox((0, 0), text, font=f, spacing=14, align="center")
        w, h = box[2] - box[0], box[3] - box[1]
    d.multiline_text(((size[0] - w) // 2 - box[0], (size[1] - h) // 2 - box[1]), text, font=f,
                     fill="white", spacing=14, align="center")
    img.save(path)


def brand_band(path: Path, size=(1080, 371)) -> None:
    img = Image.new("RGB", size, BG)
    d = ImageDraw.Draw(img)
    icon = Image.open(ICON).convert("RGBA").resize((96, 96))
    name, sub = "Aegis", "The money assistant that shows its work"
    f1, f2 = font(56), font(32, bold=False)
    w1 = d.textlength(name, font=f1)
    x = int((size[0] - (96 + 24 + w1)) // 2)
    img.paste(icon, (x, 110), icon)
    d.text((x + 96 + 24, 120), name, font=f1, fill="white")
    w2 = d.textlength(sub, font=f2)
    d.text(((size[0] - w2) // 2, 236), sub, font=f2, fill=ACCENT)
    img.save(path)


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


# --- Build ----------------------------------------------------------------------
def main() -> None:
    segments = timeline()
    tmp = Path(tempfile.mkdtemp(prefix="aegis-video-"))
    try:
        make_cards()
        raw, answer_at = {}, {}
        for seg, png in zip(CARDS, ("01-title.png", "02-diff.png", "03-hood.png", "04-end.png")):
            raw[seg] = tmp / f"raw_{seg}.mp4"
            still(VIDEO / png, raw[seg])
        for seg, (src, pieces, crop) in segments.items():
            raw[seg] = tmp / f"raw_{seg}.mp4"
            clip(src, pieces, raw[seg], tmp, crop)
            answer_at[seg] = duration(raw[seg]) - (duration(src) - pieces[-1][0] if pieces[-1][0] >= 0 else -pieces[-1][0]) + 0.2

        # Lay the lines out one after another. A card or clip lasts until its narration ends;
        # long holds on a finished result are cut to HOLD seconds after the last line.
        voice = trimmed_voice(tmp)
        shortest = {"title": TITLE_S, "diff": DIFF_S, "hood": HOOD_S, "end": END_S}
        cues, segs, offset = [], [], 0.0
        for seg in ORDER:
            t = 0.0
            for name, where, earliest, text in LINES:
                if where == seg:
                    start = max(t, answer_at[seg] if earliest == "answer" else earliest)
                    end = start + duration(voice[name])
                    cues.append((offset + start, offset + end, text, seg, voice[name]))
                    t = end + GAP
            spoken = t - GAP
            if seg in shortest:
                length = max(shortest[seg], spoken + TAIL)
            else:  # always leave time to see the result
                length = max(spoken + TAIL, min(duration(raw[seg]), max(spoken + HOLD, answer_at[seg] + 3.8)))
            length = round(length * FPS) / FPS
            chip = None
            if seg in CHIPS:
                chip = tmp / f"chip_{seg}.png"
                chip_overlay(CHIPS[seg], chip)
            segs.append(tmp / f"seg_{seg}.mp4")
            finish(raw[seg], length, segs[-1], chip)
            offset += length
            if seg == "claude":
                t2_end = offset
        base = tmp / "base.mp4"
        concat(segs, base)
        total = duration(base)

        audio_in, mix = [], []
        for i, cue in enumerate(cues):
            audio_in += ["-i", str(cue[4])]
            mix.append(f"[{i}:a]adelay={round(cue[0] * 1000)}[a{i}]")
        track = tmp / "voice.wav"
        ff(*audio_in, "-filter_complex", ";".join(mix) + ";" + "".join(f"[a{i}]" for i in range(len(cues)))
           + f"amix=inputs={len(cues)}:normalize=0,apad", "-t", f"{total:.3f}", "-ar", "48000", str(track))

        srt = "".join(f"{i}\n{srt_time(c[0])} --> {srt_time(c[1])}\n{c[2]}\n\n" for i, c in enumerate(cues, 1))
        for folder in (OUT, VIDEO):
            (folder / "captions.srt").write_text(srt)
        # The cards carry their own words, so only the clips get burned-in captions.
        burned = [(a, b + GAP, text, seg == "review") for a, b, text, seg, _ in cues if seg not in CARDS]

        # 16:9 with burned-in lower-third captions.
        inputs, chain, last = ["-i", str(base)], [], "[0:v]"
        for i, (a, b, text, top) in enumerate(burned, 1):
            png = tmp / f"cap{i}.png"
            caption_overlay(text, png, top)
            inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", str(png)]
            chain.append(f"{last}[{i}:v]overlay=0:0:enable='between(t,{a:.2f},{b - 0.05:.2f})'[v{i}]")
            last = f"[v{i}]"
        ff(*inputs, "-i", str(track), "-filter_complex", ";".join(chain), "-map", last, "-map", f"{len(burned) + 1}:a", *ENC_AV, "-movflags", "+faststart",
           "-t", f"{total:.2f}", str(OUT / "aegis-demo-16x9.mp4"))

        # 4:5 for the LinkedIn feed: caption band on top, video in the middle, brand below.
        brand = tmp / "brand.png"
        brand_band(brand)
        inputs = ["-i", str(base), "-loop", "1", "-t", f"{total:.2f}", "-i", str(brand)]
        chain = [f"color=c=0x0d111c:s=1080x1350:r={FPS}:d={total:.2f}[bg]",
                 "[0:v]scale=1080:608[vid]",
                 "[bg][vid]overlay=0:371[a]",
                 "[a][1:v]overlay=0:979[b]"]
        last = "[b]"
        for i, (a, b, text, _) in enumerate(burned, 2):  # cards carry their own words
            png = tmp / f"band{i}.png"
            band(text, png)
            inputs += ["-loop", "1", "-t", f"{total:.2f}", "-i", str(png)]
            chain.append(f"{last}[{i}:v]overlay=0:0:enable='between(t,{a:.2f},{b - 0.05:.2f})'[c{i}]")
            last = f"[c{i}]"
        ff(*inputs, "-i", str(track), "-filter_complex", ";".join(chain), "-map", last, "-map", f"{len(burned) + 2}:a", *ENC_AV, "-movflags", "+faststart",
           "-t", f"{total:.2f}", str(OUT / "aegis-demo-4x5.mp4"))

        # GIF: the last 8 s of the Claude answer, 960 px wide.
        gif_start = max(TITLE_S, t2_end - 8.5)
        ff("-ss", f"{gif_start:.2f}", "-t", "8", "-i", str(base), "-vf",
           "fps=12,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=96[p];[s1][p]paletteuse=dither=bayer",
           str(OUT / "aegis-demo.gif"))

        # The landing page's copies, with stills for before it plays.
        site = ICON.parent
        for src, name, at in (("16x9", "demo", 2), ("4x5", "demo-phone", 2)):
            shutil.copy(OUT / f"aegis-demo-{src}.mp4", site / f"{name}.mp4")
            ff("-ss", str(at), "-i", str(site / f"{name}.mp4"), "-frames:v", "1", "-q:v", "3", str(site / f"{name}-poster.jpg"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for f in ("aegis-demo-16x9.mp4", "aegis-demo-4x5.mp4", "aegis-demo.gif", "captions.srt"):
        p = OUT / f
        extra = f", {duration(p):.1f} s" if p.suffix == ".mp4" else ""
        print(f"{p.relative_to(VIDEO)}  {p.stat().st_size / 1e6:.1f} MB{extra}")


if __name__ == "__main__":
    main()
