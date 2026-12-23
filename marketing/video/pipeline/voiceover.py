"""Generate the voiceover, one clip per line of narration.py (AI voice, OpenAI TTS).

    uv run --no-config python marketing/video/pipeline/voiceover.py

Only the script text is sent. Unchanged lines are not generated again.
To use your own voice instead, save recordings as marketing/video/voice/<name>.m4a
(or .wav/.mp3), e.g. voice/01-hook.m4a. build_video.py prefers those.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from narration import LINES  # noqa: E402

from aegis.config import get_client  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "out" / "voice"
MODEL, VOICE = "gpt-4o-mini-tts", "marin"
STYLE = ("Warm, clear and confident, like a founder showing a friend something useful. Natural, "
         "brisk pace, no hype. Pronounce 'Aegis' as EE-jis.")


def main() -> None:
    client = get_client()
    if client is None:
        sys.exit("No OpenAI key set. Record your own voice instead (see the note at the top).")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, _, _, text in LINES:
        spoken = text.replace("\n", " ")
        dest, stamp = OUT / f"{name}.wav", OUT / f"{name}.sha"
        key = hashlib.sha256(f"{MODEL}|{VOICE}|{STYLE}|{spoken}".encode()).hexdigest()
        if dest.exists() and stamp.exists() and stamp.read_text() == key:
            continue
        with client.audio.speech.with_streaming_response.create(
            model=MODEL, voice=VOICE, input=spoken, instructions=STYLE, response_format="wav",
        ) as resp:
            resp.stream_to_file(dest)
        stamp.write_text(key)
        print("Wrote", dest.name)


if __name__ == "__main__":
    main()
