from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from moviepy import AudioFileClip, CompositeVideoClip, TextClip, VideoFileClip


@dataclass
class SubtitleEntry:
    start: float
    end: float
    text: str


def _parse_srt_timestamp(raw: str) -> float:
    hh_mm_ss, millis = raw.split(",")
    hours, minutes, seconds = [int(part) for part in hh_mm_ss.split(":")]
    return hours * 3600 + minutes * 60 + seconds + int(millis) / 1000


def parse_srt_entries(srt_path: str) -> list[SubtitleEntry]:
    content = Path(srt_path).read_text(encoding="utf-8").strip()
    if not content:
        return []

    entries: list[SubtitleEntry] = []
    blocks = [block.strip() for block in content.split("\n\n") if block.strip()]
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3:
            continue
        timing = lines[1]
        if " --> " not in timing:
            continue
        start_raw, end_raw = timing.split(" --> ", 1)
        entries.append(
            SubtitleEntry(
                start=_parse_srt_timestamp(start_raw),
                end=_parse_srt_timestamp(end_raw),
                text=" ".join(lines[2:]),
            )
        )
    return entries


def _resolve_positions(subtitles_position: str) -> tuple[tuple[str, int | str], tuple[str, int | str]]:
    horizontal, vertical = subtitles_position.split(",")
    horizontal = horizontal.strip().lower()
    vertical = vertical.strip().lower()

    base_y: int | str = vertical
    highlight_y: int | str = vertical
    if vertical == "top":
        base_y = 80
        highlight_y = 200
    elif vertical == "center":
        base_y = "center"
        highlight_y = 980
    elif vertical == "bottom":
        base_y = 1500
        highlight_y = 1360

    return (horizontal, base_y), (horizontal, highlight_y)


def _iter_word_timings(entry: SubtitleEntry) -> Iterable[tuple[float, float, str]]:
    words = [word for word in entry.text.split() if word]
    if not words:
        return []
    duration = max(entry.end - entry.start, 0.1)
    step = duration / len(words)
    return [
        (entry.start + index * step, entry.start + (index + 1) * step, word)
        for index, word in enumerate(words)
    ]


def generate_video_hormozi(
    combined_video_path: str,
    tts_path: str,
    subtitles_path: str,
    threads: int,
    subtitles_position: str,
    text_color: str,
    font_path: str,
    highlight_color: str,
) -> str:
    output_path = Path(tts_path).parent / "output.mp4"
    subtitle_entries = parse_srt_entries(subtitles_path)
    base_position, highlight_position = _resolve_positions(subtitles_position)

    base_video = VideoFileClip(str(combined_video_path))
    audio = AudioFileClip(tts_path)
    target_duration = min(base_video.duration, audio.duration)

    clips = [base_video.subclipped(0, target_duration)]
    for entry in subtitle_entries:
        base_text = TextClip(
            font=font_path,
            text=entry.text.upper(),
            font_size=88,
            color="white",
            stroke_color="black",
            stroke_width=8,
        )
        clips.append(
            base_text.with_start(entry.start)
            .with_end(entry.end)
            .with_position(base_position)
        )

        for start, end, word in _iter_word_timings(entry):
            highlight = TextClip(
                font=font_path,
                text=word.upper(),
                font_size=110,
                color=highlight_color or text_color,
                stroke_color="black",
                stroke_width=10,
            )
            clips.append(
                highlight.with_start(start)
                .with_end(end)
                .with_position(highlight_position)
            )

    result = CompositeVideoClip(clips)
    result = result.with_audio(audio.subclipped(0, target_duration)).with_duration(target_duration)
    try:
        result.write_videofile(
            str(output_path),
            threads=threads or 2,
            fps=30,
            codec="libx264",
            audio_codec="aac",
            preset="medium",
        )
    finally:
        result.close()
        audio.close()
        base_video.close()

    return "output.mp4"
