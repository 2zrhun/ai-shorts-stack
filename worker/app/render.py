"""Montage final avec FFmpeg : plans + voix off + musique + sous-titres incrustés."""
import json
import logging
import random
import re
import subprocess
from pathlib import Path

from . import config

log = logging.getLogger("render")
PAD_AFTER = 0.35  # silence après chaque phrase (s)


def _run(args: list[str]) -> None:
    proc = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg a échoué : {proc.stderr[-1500:]}")


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def make_segment(clip: Path, voice: Path, out: Path) -> float:
    """Un plan calé sur la durée de sa phrase (ralenti léger puis image figée si besoin)."""
    target = duration(voice) + PAD_AFTER
    clip_dur = duration(clip)
    slow = min(max(target / clip_dur, 1.0), 1.5)
    vf = (
        f"setpts={slow:.4f}*PTS,"
        f"scale={config.OUT_W}:{config.OUT_H}:force_original_aspect_ratio=increase,"
        f"crop={config.OUT_W}:{config.OUT_H},setsar=1,fps={config.OUT_FPS},"
        f"tpad=stop_mode=clone:stop_duration={target:.2f}"
    )
    _run([
        "-i", str(clip), "-i", str(voice),
        "-filter_complex", f"[0:v]{vf}[v];[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{target:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out),
    ])
    return target


# ---------- Sous-titres ----------

def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _chunks(words: list[tuple[str, float, float]], size: int = 3):
    for i in range(0, len(words), size):
        group = words[i : i + size]
        yield " ".join(w for w, _, _ in group), group[0][1], group[-1][2]


def _simple_words(scenes: list[dict], durations: list[float]) -> list[tuple[str, float, float]]:
    """Répartit les mots de chaque phrase sur la durée de son plan (sans IA)."""
    words, t0 = [], 0.0
    for scene, dur in zip(scenes, durations):
        tokens = scene["narration"].split()
        speak = max(dur - PAD_AFTER, 0.5)
        total = sum(len(w) + 2 for w in tokens) or 1
        t = t0
        for w in tokens:
            d = speak * (len(w) + 2) / total
            words.append((w, t, t + d))
            t += d
        t0 += dur
    return words


def _whisper_words(audio: Path) -> list[tuple[str, float, float]]:
    from faster_whisper import WhisperModel  # import paresseux (lourd)

    lang = {"français": "fr", "french": "fr", "anglais": "en", "english": "en",
            "espagnol": "es", "arabe": "ar"}.get(config.LANGUAGE.lower())
    model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(audio), language=lang, word_timestamps=True, vad_filter=True)
    return [(w.word.strip(), w.start, w.end) for seg in segments for w in (seg.words or []) if w.word.strip()]


def build_subtitles(audio: Path, scenes: list[dict], durations: list[float], out: Path) -> Path | None:
    if config.SUBTITLES == "off":
        return None
    words = []
    if config.SUBTITLES == "whisper":
        try:
            words = _whisper_words(audio)
        except Exception as e:  # noqa: BLE001 — repli sur la méthode simple
            log.warning("Whisper indisponible (%s), sous-titres simples.", e)
    if not words:
        words = _simple_words(scenes, durations)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.OUT_W}
PlayResY: {config.OUT_H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{config.SUB_FONT},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,2,80,80,620,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for text, start, end in _chunks(words):
        text = re.sub(r"[{}\\]", "", text).upper()
        lines.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(max(end, start + 0.3))},Default,,0,0,0,,{text}")
    out.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return out


# ---------- Assemblage ----------

def assemble(job_dir: Path, scenes: list[dict], clips: list[Path], voices: list[Path]) -> Path:
    seg_paths, durations = [], []
    for i, (clip, voice) in enumerate(zip(clips, voices)):
        seg = job_dir / f"seg_{i:02d}.mp4"
        durations.append(make_segment(clip, voice, seg))
        seg_paths.append(seg)

    concat_list = job_dir / "concat.txt"
    concat_list.write_text("".join(f"file '{p.name}'\n" for p in seg_paths))
    joined = job_dir / "joined.mp4"
    _run(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined)])

    narration = job_dir / "narration.wav"
    _run(["-i", str(joined), "-vn", "-ac", "1", "-ar", "16000", str(narration)])
    subs = build_subtitles(narration, scenes, durations, job_dir / "subs.ass")

    music = sorted(p for p in config.MUSIC_DIR.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"})
    final = job_dir / "final.mp4"
    args = ["-i", str(joined)]
    vf = f"ass={subs.name}" if subs else "null"
    if music:
        args += ["-stream_loop", "-1", "-i", str(random.choice(music))]
        fc = (f"[0:v]{vf}[v];[1:a]volume={config.MUSIC_VOLUME},aresample=48000[m];"
              f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    else:
        fc = f"[0:v]{vf}[v];[0:a]anull[a]"
    args += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)]
    # cwd = dossier du job pour que le filtre `ass` trouve le fichier sans échappement de chemin
    proc = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args],
                          capture_output=True, text=True, cwd=job_dir)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg (montage final) a échoué : {proc.stderr[-1500:]}")
    return final
