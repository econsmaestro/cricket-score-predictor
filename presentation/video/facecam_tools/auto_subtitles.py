#!/usr/bin/env python3
"""Make an .srt from the speech in a video, locally (no cloud service, nothing uploaded).

  python3 auto_subtitles.py VIDEO.mp4 OUT.srt --model-dir sherpa-onnx-whisper-small.en
Pipeline: ffmpeg extracts and cleans the audio; pauses split it into short speech chunks (at most ~25 s);
each chunk is transcribed with Whisper (small.en) via sherpa-onnx; each sentence gets a time slice of its chunk in proportion to its length.
Timing is accurate to roughly half a second; read the text once, because speech recognition can mishear names and numbers.
Model: https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models  (sherpa-onnx-whisper-small.en.tar.bz2). Needs: pip install sherpa-onnx numpy"""
import argparse, re, subprocess, pathlib, tempfile, wave, numpy as np, sherpa_onnx
ap = argparse.ArgumentParser(); ap.add_argument("video"); ap.add_argument("out"); ap.add_argument("--model-dir", required=True)
ap.add_argument("--pause", type=float, default=0.25); ap.add_argument("--max-chunk", type=float, default=22.0); ap.add_argument("--line", type=int, default=42)
a = ap.parse_args(); md = pathlib.Path(a.model_dir); name = md.name.replace("sherpa-onnx-whisper-", "")
tmp = pathlib.Path(tempfile.mkdtemp()); wav = tmp / "a.wav"
subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", "-af", "highpass=f=80,loudnorm=I=-16:TP=-1.5", str(wav)], check=True)
with wave.open(str(wav)) as w: sr = w.getframerate(); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
dur = len(x) / sr
o = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", f"silencedetect=n=-35dB:d={a.pause}", "-f", "null", "-"], capture_output=True, text=True).stderr
st = [float(v) for v in re.findall(r"silence_start: ([\d.e+-]+)", o)]; en = [float(v) for v in re.findall(r"silence_end: ([\d.e+-]+)", o)]
speech = []; t = 0.0
for s, e in zip(st, en):
    if s - t > 0.2: speech.append((t, s))
    t = e
if dur - t > 0.2: speech.append((t, dur))
chunks = []; cur = None
for s, e in speech:                                   # merge neighbouring speech into chunks of <= max-chunk seconds
    if cur and e - cur[0] <= a.max_chunk: cur = (cur[0], e)
    else:
        if cur: chunks.append(cur)
        cur = (s, e)
if cur: chunks.append(cur)
split = []
for s, e in chunks:                                   # a single unbroken stretch can still exceed Whisper's 30 s limit: cut it evenly
    n = int((e - s) // 27) + 1
    split += [(s + (e - s) * i / n, s + (e - s) * (i + 1) / n) for i in range(n)]
chunks = split
rec = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=str(md / f"{name}-encoder.int8.onnx"), decoder=str(md / f"{name}-decoder.int8.onnx"), tokens=str(md / f"{name}-tokens.txt"), language="en", task="transcribe", num_threads=4)
def ts(v): return f"{int(v // 3600):02d}:{int(v % 3600 // 60):02d}:{v % 60:06.3f}".replace(".", ",")
def wrap(t):
    lines = []; cur = ""
    for wd in t.split():
        if cur and len(cur) + len(wd) + 1 > a.line: lines.append(cur); cur = wd
        else: cur = (cur + " " + wd).strip()
    lines.append(cur); return "\n".join(lines)
FIXES = [  # known mishearings of this project's vocabulary (edit freely)
    (r"\b(?:Krik|Crick|Kri[ck]+) predicted\b", "CricPredict predicted"), (r"\b(?:Cricket Predict|Krik predict|Crick ?predict|Kri[ck]+ ?predict)\b", "CricPredict"),
    (r"\bfueling\b|\bfeeling (?=first model|will)|\bfeelding\b", "fielding "), (r"\bmisfeels\b", "misfields"), (r"\bNaden Smith\b|\bNathan Smythe\b", "Nathan Smith"),
    (r"\bback test\b", "backtest"), (r"\beach 11\b", "each XI"), (r"\brun-offs\b", "run-outs"), (r"\bSecond Slip\b", "second slip"),
    (r"\b(\d{2,3}) for (\d{1,2})\b(?! overs)", r"\1/\2")]
def clean(t):
    for pat, rep in FIXES: t = re.sub(pat, rep, t, flags=re.I if "Kri" in pat else 0)
    t = re.sub(r"\b(predicted) \1\b", r"\1", t, flags=re.I)
    return re.sub(r"\s+", " ", t).replace("fielding  ", "fielding ").strip()
cues = []
for s, e in chunks:
    s0 = max(0, s - 0.15); e0 = min(dur, e + 0.15)
    stm = rec.create_stream(); stm.accept_waveform(sr, x[int(s0 * sr):int(e0 * sr)]); rec.decode_stream(stm)
    text = clean(stm.result.text.strip())
    if not text: continue
    sents = [p for p in re.split(r"(?<=[.!?])\s+", text) if p]; tot = sum(len(p) for p in sents); t = s0
    for p in sents:
        d = (e0 - s0) * len(p) / tot; cues.append((t, t + d - 0.04, p.strip())); t += d
open(a.out, "w").write("\n".join(f"{i}\n{ts(s)} --> {ts(e)}\n{wrap(p)}\n" for i, (s, e, p) in enumerate(cues, 1)))
print(f"wrote {a.out}: {len(cues)} cues from {len(chunks)} speech chunks, {dur:.0f}s of audio")
