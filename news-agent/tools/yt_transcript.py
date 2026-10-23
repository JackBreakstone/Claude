"""YouTube transcript without downloading the video: takes YouTube's own subtitles.

Usage: python3 yt_transcript.py <youtube_url_or_id> [language] [outdir]
  language: de, en, fr, uk... (default: the video's original language)
Writes <outdir>/<id>.transcript.json and <id>.transcript.txt with [mm:ss] timecodes,
same shape as transcribe.py, plus video metadata (title, channel, upload time, live or not).

From the cloud YouTube asks to "confirm you're not a bot" and gives no audio,
but the embedded-player client still returns metadata and subtitles. Requests are few on purpose:
YouTube answers 429 (too many requests) quickly.
"""
import datetime, json, os, re, subprocess, sys, time, urllib.request

src = sys.argv[1]
want_lang = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "-" else None
outdir = sys.argv[3] if len(sys.argv) > 3 else "."
vid = re.search(r"(?:v=|youtu\.be/|/live/|/shorts/)([\w-]{11})", src)
vid = vid.group(1) if vid else src
url = f"https://www.youtube.com/watch?v={vid}"

YTDLP = ["yt-dlp", "--js-runtimes", "node", "--extractor-args", "youtube:player_client=web_embedded",
         "--ignore-no-formats-error", "--no-warnings", "-J", url]


def get_info():
    for wait in (0, 5, 15, 40):
        time.sleep(wait)
        r = subprocess.run(YTDLP, capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return json.loads(r.stdout)
        err = r.stderr.strip().splitlines()[-1:] or ["?"]
        print("yt-dlp:", err[0], file=sys.stderr)
    sys.exit("НЕ ПОЛУЧЕНО: YouTube не отдал данные о видео")


def get(u):
    for wait in (0, 5, 15, 40):
        time.sleep(wait)
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=60).read().decode("utf8")
        except Exception as e:  # 429 and network hiccups: wait and retry
            print("subtitles:", e, file=sys.stderr)
    sys.exit("НЕ ПОЛУЧЕНО: YouTube не отдал субтитры")


info = get_info()
manual = info.get("subtitles") or {}
auto = info.get("automatic_captions") or {}
# Order of preference: subtitles uploaded by the channel, then YouTube's own speech recognition
# in the language that was spoken ("-orig"), never YouTube's machine translation.
track, kind = None, None
if want_lang and want_lang in manual:
    track, kind = want_lang, "manual"
elif want_lang and (want_lang + "-orig") in auto:
    track, kind = want_lang + "-orig", "auto"
elif not want_lang:
    orig = [k for k in auto if k.endswith("-orig")]
    if len(orig) > 1:
        # The video has YouTube's AI-dubbed audio tracks, each with its own "-orig" recognition.
        # Only one is the spoken original: take the one in the title's language (the channel writes
        # the title in the video's language), else English.
        title = (info.get("title") or "").lower()
        stop = {"en": r"\b(the|and|of|on|in|with|for|to)\b", "de": r"\b(und|der|die|das|mit|für|zu)\b",
                "fr": r"\b(et|le|la|les|des|du|avec|pour)\b", "uk": r"[іїєґ]|\b(та|з|на|про)\b",
                "ru": r"[ыэъ]|\b(и|с|на|о|по)\b", "pl": r"[ąęłńśźż]|\b(i|z|na|w|o)\b",
                "it": r"\b(e|il|di|con|per|della)\b", "es": r"\b(y|el|los|las|con|para|del)\b"}
        score = {l: len(re.findall(p, title)) for l, p in stop.items()}
        best = [l for l in sorted(score, key=score.get, reverse=True) if score[l] and any(k.split("-")[0] == l for k in orig)]
        pick = best[0] if best else "en"
        orig = [k for k in orig if k.split("-")[0] == pick] or orig
    if orig:
        lang0 = orig[0][:-5]
        track, kind = (lang0, "manual") if lang0 in manual else (orig[0], "auto")
    elif len(manual) == 1:
        track, kind = next(iter(manual)), "manual"
    elif want_lang is None and info.get("language") in auto:
        track, kind = info["language"], "auto"
if not track:
    # Jack's rule (19.10): no YouTube transcript means an error, nothing else is tried.
    sys.exit("ОШИБКА: стенограмма отсутствует")

fmts = (manual if kind == "manual" else auto)[track]
j3 = next(f["url"] for f in fmts if f.get("ext") == "json3")
events = json.loads(get(j3)).get("events", [])

# Auto subtitles come as short lines; glue them into paragraphs on pauses or at sentence ends.
words = []
for e in events:
    t = "".join(s.get("utf8", "") for s in e.get("segs", [])).replace("\n", " ").strip()
    if t:
        words.append((e["tStartMs"] / 1000, e["tStartMs"] / 1000 + e.get("dDurationMs", 0) / 1000, t))
paras, cur = [], None
for start, end, t in words:
    if cur and (start - cur["end"] > 2.5 or (len(cur["text"]) > 500 and cur["text"][-1] in ".?!")):
        paras.append(cur)
        cur = None
    if not cur:
        cur = {"start": round(start, 1), "end": end, "text": t}
    else:
        cur["text"] += " " + t
        cur["end"] = end
if cur:
    paras.append(cur)
for p in paras:
    p["end"] = round(p["end"], 1)


def msk(ts):
    if not ts:
        return None
    return datetime.datetime.fromtimestamp(ts, datetime.timezone(datetime.timedelta(hours=3))).strftime("%d.%m.%Y %H:%M мск")


def tc(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


meta = {"url": url, "id": vid, "title": info.get("title"), "channel": info.get("channel"),
        "upload_date": info.get("upload_date"), "published_msk": msk(info.get("timestamp")),
        "live_start_msk": msk(info.get("release_timestamp")), "was_live": info.get("was_live"),
        "is_live_now": info.get("is_live"), "duration_sec": info.get("duration"),
        "subtitles": kind, "language": track.replace("-orig", ""),
        "description": (info.get("description") or "")[:1500]}
os.makedirs(outdir, exist_ok=True)
base = os.path.join(outdir, vid)
json.dump({"meta": meta, "segments": paras}, open(base + ".transcript.json", "w"), ensure_ascii=False, indent=1)
with open(base + ".transcript.txt", "w") as f:
    f.write(json.dumps({k: v for k, v in meta.items() if k != "description"}, ensure_ascii=False) + "\n\n")
    for p in paras:
        f.write(f"[{tc(p['start'])}] {p['text']}\n")
print(json.dumps({k: v for k, v in meta.items() if k != "description"}, ensure_ascii=False))
