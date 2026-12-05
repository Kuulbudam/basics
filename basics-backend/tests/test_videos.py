"""Suggested videos per note module: off without a key, cached per query, and
never sending the key or bad ids to the browser."""

from app.services import videos


def test_query_uses_subject_module_title_and_concepts_in_the_module():
    q = videos.build_query("Anatomy", "Body cavities", "The dorsal cavity and the ventral cavity hold organs.",
                           ["dorsal cavity", "ventral cavity", "mandible"])
    assert q == "Anatomy Body cavities dorsal cavity ventral cavity"


def test_generic_part_titles_are_left_out():
    assert videos.build_query("Anatomy", "Part 3", "The mandible moves.", ["mandible"]) == "Anatomy mandible"


def test_search_keeps_only_real_video_ids(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"items": [
                {"id": {"videoId": "abcdefghijk"}, "snippet": {"title": "Skull", "channelTitle": "Ch",
                 "thumbnails": {"medium": {"url": "https://i.ytimg.com/vi/abcdefghijk/mqdefault.jpg"}}}},
                {"id": {"videoId": "bad id <script>"}, "snippet": {"title": "x"}},
                {"id": {"videoId": "zyxwvutsrqp"}, "snippet": {"title": "Jaw", "thumbnails": {"medium": {"url": "https://evil.example/x.jpg"}}}},
            ]}

    monkeypatch.setattr(videos.httpx, "get", lambda *a, **k: Response())
    out = videos._search("anatomy")
    assert [v["id"] for v in out] == ["abcdefghijk", "zyxwvutsrqp"]
    assert out[1]["thumb"].startswith("https://i.ytimg.com/vi/zyxwvutsrqp/")
    assert all("key" not in v for v in out)


def test_module_videos_are_off_without_a_key_and_cached_with_one(monkeypatch):
    import dataclasses
    import pytest
    from app.core import config
    from app.core.errors import AppError
    from app.services import notes
    from tests.helpers import NOTE_TEXT, fresh, make_rogue

    db = fresh()
    rory = make_rogue(db)
    other = make_rogue(db, "other@example.com", "Other")
    note = notes.create_note(db, rory, title="The skull", body=NOTE_TEXT)
    notes.generate_basics(db, rory, note["id"])          # jobs run inline in tests
    assert notes.get_note(db, rory, note["id"])["map"]["sections"]

    monkeypatch.setattr(config, "get_settings", lambda: dataclasses.replace(config.AppSettings(), youtube_api_key=""))
    monkeypatch.setattr(videos, "get_settings", config.get_settings)
    off = videos.for_module(db, rory, note["id"], 0)
    assert off["enabled"] is False and off["videos"] == []

    calls = []
    monkeypatch.setattr(videos, "get_settings", lambda: dataclasses.replace(config.AppSettings(), youtube_api_key="k", rate_limit_enabled=False))
    monkeypatch.setattr(videos, "_search", lambda q: calls.append(q) or [{"id": "abcdefghijk", "title": "t", "channel": "c", "thumb": "", "published": ""}])
    first = videos.for_module(db, rory, note["id"], 0)
    again = videos.for_module(db, rory, note["id"], 0)
    assert first["videos"] and again["videos"] == first["videos"] and len(calls) == 1

    with pytest.raises(AppError):
        videos.for_module(db, other, note["id"], 0)        # not their note
    with pytest.raises(AppError):
        videos.for_module(db, rory, note["id"], 99)
