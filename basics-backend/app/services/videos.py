"""Suggested YouTube videos for one module of a note.

The query is built from the note's subject, the module title and the key
concepts that module mentions. Results are cached per query (video_searches)
for CACHE_DAYS, because each YouTube search costs 100 of the 10,000 daily
quota units. Without BASICS_YOUTUBE_API_KEY the feature is simply off.
"""

from __future__ import annotations

import html
import logging
import re
from datetime import timedelta

import httpx

from app.core import ratelimit
from app.core.config import get_settings
from app.core.context import Ctx
from app.core.db import Database, dumps, iso, loads, now
from app.core.errors import bad_request
from app.services import notes as notes_service

logger = logging.getLogger("basics.videos")

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
CACHE_DAYS = 14
PER_MODULE = 4
DAILY_SEARCHES = 90               # 90 x 100 units stays under the free 10,000 a day
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def enabled() -> bool:
    return bool(get_settings().youtube_api_key)


def build_query(subject: str, title: str, module_text: str, concepts: list[str]) -> str:
    """Subject + module title + up to two key concepts the module mentions."""
    lowered = (module_text or "").lower()
    title_l = (title or "").lower()
    picked = [c for c in concepts if c.lower() in lowered and c.lower() not in title_l][:2]
    generic = re.fullmatch(r"part \d+", title_l.strip() or "part 0") is not None
    words = [subject or ""] + ([] if generic else [title]) + picked
    query = " ".join(" ".join(w.split()) for w in words if w and w.strip())
    return query[:120] or (subject or "study")


def _search(query: str) -> list[dict]:
    params = {
        "part": "snippet",
        "type": "video",
        "q": query + " explained",
        "maxResults": PER_MODULE + 2,
        "safeSearch": "strict",
        "videoEmbeddable": "true",
        "relevanceLanguage": "en",
        "key": get_settings().youtube_api_key,
    }
    response = httpx.get(SEARCH_URL, params=params, timeout=8.0)
    response.raise_for_status()
    videos = []
    for item in response.json().get("items", []):
        video_id = (item.get("id") or {}).get("videoId", "")
        snippet = item.get("snippet") or {}
        if not _VIDEO_ID.match(video_id):
            continue
        thumbs = snippet.get("thumbnails") or {}
        thumb = (thumbs.get("medium") or thumbs.get("high") or thumbs.get("default") or {}).get("url", "")
        videos.append({
            "id": video_id,
            "title": html.unescape(snippet.get("title", "")),
            "channel": html.unescape(snippet.get("channelTitle", "")),
            "thumb": thumb if thumb.startswith("https://i.ytimg.com/") else f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
            "published": (snippet.get("publishedAt") or "")[:10],
        })
        if len(videos) >= PER_MODULE:
            break
    return videos


def for_module(db: Database, ctx: Ctx, note_id: str, module: int) -> dict:
    with db.reader() as c:
        row = notes_service.get_visible(c, ctx, note_id)
    map_dict = loads(row["map_json"], None)
    sections = notes_service.map_sections(map_dict, row["body"])
    if not sections:
        return {"enabled": enabled(), "query": "", "videos": []}
    if module < 0 or module >= len(sections):
        raise bad_request("That module does not exist.")

    body = row["body"] or ""
    start = sections[module].get("at", 0)
    end = sections[module + 1].get("at", len(body)) if module + 1 < len(sections) else len(body)
    anchor = (map_dict or {}).get("anchor")
    concepts = [n["name"] for n in (map_dict or {}).get("nodes", []) if n.get("id") != anchor]
    subject = row.get("subject") or ""
    query = build_query(subject or row.get("title", ""), sections[module]["title"], body[start:end], concepts)

    if not enabled():
        return {"enabled": False, "query": query, "videos": []}

    key = query.lower()
    with db.reader() as c:
        cached = c.one("SELECT results_json, fetched_at FROM video_searches WHERE query = ?", (key,))
    if cached and cached["fetched_at"] >= iso(now() - timedelta(days=CACHE_DAYS)):
        return {"enabled": True, "query": query, "videos": loads(cached["results_json"], [])}

    ratelimit.hit(db, f"videos:user:{ctx.user_id}", 40, 3600, "You have looked up many videos this hour. Try again later.")
    ratelimit.hit(db, "videos:global", DAILY_SEARCHES, 86400, "Video suggestions are resting for today. Try again tomorrow.")
    try:
        videos = _search(query)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("YouTube search failed for %r: %s", query, exc)
        return {"enabled": True, "query": query, "videos": [], "error": "Videos could not be loaded right now."}

    with db.tx() as c:
        c.execute("DELETE FROM video_searches WHERE query = ?", (key,))
        c.execute(
            "INSERT INTO video_searches (query, results_json, fetched_at) VALUES (?, ?, ?)",
            (key, dumps(videos), iso()),
        )
    return {"enabled": True, "query": query, "videos": videos}
