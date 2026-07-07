import argparse
import json
import os
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from moviepy import AudioFileClip, VideoFileClip

from app.rendering.stock import build_descriptive_search_terms, search_stock_videos
from app.rendering.subtitles import generate_video_hormozi
from app.tts.providers import resolve_tts_provider, synthesize_tts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Isolated MoneyPrinter render runner.")
    parser.add_argument("--backend-path", required=True)
    parser.add_argument("--payload-file", required=True)
    parser.add_argument("--result-file", required=True)
    parser.add_argument("--tmp-dir", required=True)
    parser.add_argument("--subtitles-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--songs-dir", required=True)
    parser.add_argument("--env-file", required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--tenant-id", required=True)
    return parser.parse_args()


def write_result(result_file: Path, payload: dict[str, Any]) -> None:
    result_file.parent.mkdir(parents=True, exist_ok=True)
    result_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def resolve_output_path(output_dir: Path, result_path: str) -> Path:
    candidate = Path(result_path)
    if candidate.is_absolute():
        return candidate
    return (output_dir / candidate.name).resolve()


def resolve_audio_duration(tmp_dir: Path) -> float | None:
    audio_candidates = sorted(tmp_dir.glob("*.mp3"), key=lambda path: path.stat().st_mtime)
    if not audio_candidates:
        return None

    final_audio_path = audio_candidates[-1]
    audio_clip = AudioFileClip(str(final_audio_path))
    try:
        return float(audio_clip.duration)
    finally:
        audio_clip.close()


def resolve_video_duration(output_path: Path) -> float | None:
    if not output_path.exists():
        return None
    video_clip = VideoFileClip(str(output_path))
    try:
        return float(video_clip.duration)
    finally:
        video_clip.close()


def patch_upstream_modules(
    *,
    backend_path: Path,
    tmp_dir: Path,
    subtitles_dir: Path,
    output_dir: Path,
    songs_dir: Path,
    env_file: Path,
    payload: dict[str, Any],
) -> tuple[Any, Any]:
    repo_root = backend_path.parent
    fonts_dir = repo_root / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)

    expected_bold_font = fonts_dir / "bold_font.ttf"
    if not expected_bold_font.exists():
        fallback_fonts = [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
        ]
        for fallback_font in fallback_fonts:
            if fallback_font.exists():
                shutil.copy2(fallback_font, expected_bold_font)
                break

    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))

    import pipeline  # type: ignore
    import tiktokvoice  # type: ignore
    import utils  # type: ignore
    import video  # type: ignore

    utils.BASE_DIR = backend_path
    utils.PROJECT_ROOT = output_dir
    utils.TEMP_DIR = tmp_dir
    utils.SUBTITLES_DIR = subtitles_dir
    utils.SONGS_DIR = songs_dir
    utils.FONTS_DIR = fonts_dir
    utils.ENV_FILE = env_file

    video.TEMP_DIR = tmp_dir
    video.SUBTITLES_DIR = subtitles_dir
    video.FONTS_DIR = fonts_dir
    video.ENV_FILE = env_file
    video.ASSEMBLY_AI_API_KEY = os.getenv("ASSEMBLY_AI_API_KEY")
    video.save_video.__defaults__ = (str(tmp_dir),)

    pipeline.BASE_DIR = backend_path
    pipeline.PROJECT_ROOT = output_dir
    pipeline.TEMP_DIR = tmp_dir
    pipeline.SUBTITLES_DIR = subtitles_dir
    pipeline.SONGS_DIR = songs_dir

    upstream_generate_script = pipeline.generate_script
    upstream_search = pipeline.search_for_stock_videos
    upstream_generate_subtitles = video.generate_subtitles

    def generate_metadata_override(video_subject, script, ai_model):
        title = str(
            payload.get("best_title")
            or payload.get("title")
            or f"{video_subject}".strip().title()
        ).strip()
        description = str(
            payload.get("description")
            or payload.get("customPrompt")
            or f"Short video about {video_subject}."
        ).strip()

        tags_value = payload.get("tags")
        if isinstance(tags_value, list):
            keywords = [str(tag).strip() for tag in tags_value if str(tag).strip()]
        elif isinstance(payload.get("tags_csv"), str) and payload["tags_csv"].strip():
            keywords = [tag.strip() for tag in payload["tags_csv"].split(",") if tag.strip()]
        else:
            keywords = build_descriptive_search_terms(
                subject=str(video_subject),
                script=str(script),
                custom_prompt=payload.get("customPrompt"),
                amount=6,
            )

        return title, description, keywords[:6]

    def generate_script_override(video_subject, paragraph_number, ai_model, voice, custom_prompt):
        if payload.get("script"):
            return payload["script"]
        return upstream_generate_script(video_subject, paragraph_number, ai_model, voice, custom_prompt)

    def tts_override(text: str, voice: str = "none", filename: str = "output.mp3", play_sound: bool = False):
        synthesize_tts(
            text=text,
            voice=voice,
            filename=filename,
            payload=payload,
            fallback_tts=tiktokvoice.tts,
        )

    def search_terms_override(video_subject, amount_of_stock_videos, script, ai_model):
        return build_descriptive_search_terms(
            subject=str(video_subject),
            script=str(script),
            custom_prompt=payload.get("customPrompt"),
            amount=amount_of_stock_videos,
        )

    def stock_search_override(query, api_key, it, min_dur):
        return search_stock_videos(query, api_key, it, min_dur, payload, upstream_search)

    def generate_subtitles_override(audio_path, sentences, audio_clips, voice):
        assemblyai_key = os.getenv("ASSEMBLY_AI_API_KEY")
        if assemblyai_key:
            try:
                import assemblyai as aai  # type: ignore

                language_mapping = {
                    "br": "pt",
                    "id": "en",
                    "jp": "ja",
                    "kr": "ko",
                }
                language_code = language_mapping.get(voice, voice)
                aai.settings.api_key = assemblyai_key
                config = aai.TranscriptionConfig(
                    speech_models=["universal-2"],
                    language_code=language_code,
                )
                transcript = aai.Transcriber().transcribe(audio_path, config)
                if getattr(transcript, "status", None) == "error":
                    raise RuntimeError(getattr(transcript, "error", "Unknown AssemblyAI error"))

                subtitles = transcript.export_subtitles_srt()
                video.SUBTITLES_DIR.mkdir(parents=True, exist_ok=True)
                subtitles_path = video.SUBTITLES_DIR / f"{uuid4()}.srt"
                subtitles_path.write_text(subtitles, encoding="utf-8")
                return str(subtitles_path)
            except Exception as exc:
                video.log(
                    f"[!] AssemblyAI subtitle generation failed. Falling back to local subtitles. ({exc})",
                    "warning",
                )

        original_key = getattr(video, "ASSEMBLY_AI_API_KEY", None)
        try:
            video.ASSEMBLY_AI_API_KEY = ""
            return upstream_generate_subtitles(audio_path, sentences, audio_clips, voice)
        finally:
            video.ASSEMBLY_AI_API_KEY = original_key

    pipeline.generate_script = generate_script_override
    pipeline.generate_metadata = generate_metadata_override
    pipeline.tts = tts_override
    pipeline.get_search_terms = search_terms_override
    pipeline.search_for_stock_videos = stock_search_override
    pipeline.generate_subtitles = generate_subtitles_override
    video.generate_subtitles = generate_subtitles_override

    subtitle_style = payload.get("subtitle_style", "classic")
    if subtitle_style == "hormozi":
        def hormozi_generate_video(
            combined_video_path,
            tts_path,
            subtitles_path,
            threads,
            subtitles_position,
            text_color,
        ):
            font_path = str((fonts_dir / "bold_font.ttf").resolve())
            return generate_video_hormozi(
                combined_video_path=combined_video_path,
                tts_path=tts_path,
                subtitles_path=subtitles_path,
                threads=threads,
                subtitles_position=subtitles_position,
                text_color=text_color,
                font_path=font_path,
                highlight_color=str(payload.get("subtitleHighlightColor") or text_color or "#FCEE0A"),
            )

        video.generate_video = hormozi_generate_video
        pipeline.generate_video = hormozi_generate_video

    return pipeline, tiktokvoice


def main() -> int:
    args = parse_args()

    backend_path = Path(args.backend_path).expanduser().resolve()
    payload_file = Path(args.payload_file).expanduser().resolve()
    result_file = Path(args.result_file).expanduser().resolve()
    tmp_dir = Path(args.tmp_dir).expanduser().resolve()
    subtitles_dir = Path(args.subtitles_dir).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve()
    songs_dir = Path(args.songs_dir).expanduser().resolve()
    env_file = Path(args.env_file).expanduser().resolve()

    for directory in (tmp_dir, subtitles_dir, output_dir):
        directory.mkdir(parents=True, exist_ok=True)

    if env_file.exists():
        load_dotenv(env_file)

    if not backend_path.exists():
        write_result(
            result_file,
            {
                "ok": False,
                "error": f"MoneyPrinter backend path does not exist: {backend_path}",
                "details": {"backend_path": str(backend_path)},
            },
        )
        return 1

    try:
        payload = json.loads(payload_file.read_text(encoding="utf-8"))
        pipeline, _ = patch_upstream_modules(
            backend_path=backend_path,
            tmp_dir=tmp_dir,
            subtitles_dir=subtitles_dir,
            output_dir=output_dir,
            songs_dir=songs_dir,
            env_file=env_file,
            payload=payload,
        )

        result_path = pipeline.run_generation_pipeline(
            data=payload,
            is_cancelled=lambda: False,
            on_log=None,
        )
        output_path = resolve_output_path(output_dir, result_path)
        audio_duration_seconds = resolve_audio_duration(tmp_dir)
        video_duration_seconds = resolve_video_duration(output_path)

        write_result(
            result_file,
            {
                "ok": True,
                "output_path": str(output_path),
                "details": {
                    "job_id": args.job_id,
                    "tenant_id": args.tenant_id,
                    "tts_provider": resolve_tts_provider(payload),
                    "render_provider": "moneyprinter",
                    "subtitle_style": payload.get("subtitle_style", "classic"),
                    "stock_provider": payload.get("stock_provider", "pexels"),
                    "audio_duration_seconds": audio_duration_seconds,
                    "video_duration_seconds": video_duration_seconds,
                },
            },
        )
        return 0
    except Exception as exc:
        write_result(
            result_file,
            {
                "ok": False,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "details": {
                    "job_id": args.job_id,
                    "tenant_id": args.tenant_id,
                },
            },
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
