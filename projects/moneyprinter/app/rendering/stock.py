import os
import re
from collections import Counter
from typing import Any

import requests


STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "your",
    "about",
    "have",
    "just",
    "into",
    "when",
    "they",
    "them",
    "will",
    "been",
    "make",
    "more",
    "very",
}


def build_descriptive_search_terms(
    subject: str,
    script: str,
    custom_prompt: str | None,
    amount: int,
) -> list[str]:
    combined = " ".join(filter(None, [subject, custom_prompt, script]))
    words = re.findall(r"[A-Za-z]{4,}", combined.lower())
    filtered = [word for word in words if word not in STOPWORDS]
    counts = Counter(filtered)

    terms = [subject.strip()]
    for word, _ in counts.most_common(max(amount * 2, 6)):
        if word not in subject.lower():
            terms.append(f"{subject} {word}")
        if len(terms) >= amount:
            break

    while len(terms) < amount:
        terms.append(subject.strip())

    return terms[:amount]


def search_pixabay_videos(query: str, _: str | None, it: int, min_dur: int) -> list[str]:
    api_key = os.getenv("PIXABAY_API_KEY", "")
    if not api_key:
        return []

    response = requests.get(
        "https://pixabay.com/api/videos/",
        params={"key": api_key, "q": query, "per_page": it},
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()

    urls: list[str] = []
    for hit in payload.get("hits", []):
        if hit.get("duration", 0) < min_dur:
            continue
        videos = hit.get("videos", {})
        best = videos.get("large") or videos.get("medium") or videos.get("small") or {}
        url = best.get("url")
        if url:
            urls.append(url)
    return urls


def search_stock_videos(
    query: str,
    api_key: str | None,
    it: int,
    min_dur: int,
    payload: dict[str, Any],
    upstream_search,
) -> list[str]:
    provider = payload.get("stock_provider", "pexels")
    if provider == "pixabay":
        results = search_pixabay_videos(query, api_key, it, min_dur)
        if results:
            return results
    return upstream_search(query, api_key, it, min_dur)
