"""Speech-to-text for video/audio with faster-whisper (runs locally, free).

Usage: python3 transcribe.py <audio_or_video_file> [model] [language]
  model: small | medium | large-v3 (default medium); language: de, en, uk... (default: auto)
Writes <file>.transcript.json and <file>.transcript.txt with [mm:ss] timecodes.
"""
import json, subprocess, sys, time

import numpy as np
from faster_whisper import WhisperModel

src = sys.argv[1]
model_name = sys.argv[2] if len(sys.argv) > 2 else "medium"
lang = sys.argv[3] if len(sys.argv) > 3 else None

t0 = time.time()
model = WhisperModel(model_name, device="cpu", compute_type="int8")
# Decode with ffmpeg ourselves: avoids PyAV version issues.
pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                     capture_output=True, check=True).stdout
audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=5)
out = []
for s in segments:
    out.append({"start": round(s.start, 1), "end": round(s.end, 1), "text": s.text.strip()})
elapsed = round(time.time() - t0)

def tc(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"

meta = {"file": src, "model": model_name, "language": info.language,
        "language_probability": round(info.language_probability, 2),
        "duration_sec": round(info.duration), "processing_sec": elapsed}
json.dump({"meta": meta, "segments": out}, open(src + ".transcript.json", "w"), ensure_ascii=False, indent=1)
with open(src + ".transcript.txt", "w") as f:
    f.write(json.dumps(meta, ensure_ascii=False) + "\n\n")
    for s in out:
        f.write(f"[{tc(s['start'])}] {s['text']}\n")
print(json.dumps(meta, ensure_ascii=False))
