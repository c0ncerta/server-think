from pathlib import Path
from typing import Any, Callable

import requests


def resolve_tts_provider(payload: dict[str, Any]) -> str:
    if payload.get("elevenlabs_api_key") and payload.get("voice_id"):
        return "elevenlabs"
    return "tiktok"


def synthesize_elevenlabs(
    *,
    text: str,
    filename: str,
    api_key: str,
    voice_id: str,
    model_id: str | None = None,
) -> None:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload = {
        "text": text,
        "model_id": model_id or "eleven_multilingual_v2",
    }
    response = requests.post(url, headers=headers, json=payload, timeout=60)
    response.raise_for_status()
    Path(filename).write_bytes(response.content)


def synthesize_tts(
    *,
    text: str,
    voice: str,
    filename: str,
    payload: dict[str, Any],
    fallback_tts: Callable[..., None],
) -> str:
    provider = resolve_tts_provider(payload)
    if provider == "elevenlabs":
        synthesize_elevenlabs(
            text=text,
            filename=filename,
            api_key=str(payload["elevenlabs_api_key"]),
            voice_id=str(payload["voice_id"]),
            model_id=payload.get("elevenlabs_model_id"),
        )
        return provider

    fallback_tts(text, voice, filename=filename)
    return provider
