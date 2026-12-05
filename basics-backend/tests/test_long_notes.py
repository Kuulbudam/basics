"""Long notes are read in parts, so highlights and concepts cover the whole note,
not only its first few thousand characters."""

from app.engine import BasicsEngine
from app.engine.engine import merge_maps, split_sections
from app.engine.providers.mock import MockProvider
from app.engine.schemas import Highlight, MapNode, TopicMap
from app.engine.settings import EngineSettings

PARA = (
    "The skull protects the brain and supports the face. The cranium encloses the brain. "
    "The mandible is the only movable bone of the skull and holds the lower teeth. "
)


class CountingProvider:
    name = "counting"
    model = "counting"

    def __init__(self):
        self.inner = MockProvider()
        self.parts = []

    def complete(self, request):
        text = request.user if hasattr(request, "user") else ""
        if "TASK - EXPLODED VIEW" in text:
            self.parts.append(text)
        return self.inner.complete(request)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def node(id, name, parent=None):
    return MapNode(id=id, name=name, parent=parent, summary="s", role_in_anchor="r")


def test_short_text_is_one_section():
    assert split_sections("A short note.", 100, 6) == ["A short note."]


def test_long_text_splits_at_paragraphs_and_sentences_within_the_limit():
    text = "\n\n".join([PARA * 3] * 6)
    parts = split_sections(text, 600, 10)
    assert len(parts) > 1
    assert all(len(p) <= 600 for p in parts)
    assert " ".join(" ".join(parts).split()) == " ".join(text.split())


def test_sections_are_capped():
    text = "\n\n".join([PARA] * 50)
    assert len(split_sections(text, 300, 3)) == 3


def test_a_single_huge_sentence_is_still_cut():
    text = "word " * 2000
    parts = split_sections(text, 500, 50)
    assert all(len(p) <= 500 for p in parts)


def test_merge_keeps_known_concepts_and_hangs_new_ones_under_the_anchor():
    base = TopicMap(topic="Skull", anchor="skull", nodes=[node("skull", "skull"), node("cranium", "cranium", "skull")],
                    highlights=[Highlight(phrase="cranium", node="cranium")])
    extra = TopicMap(topic="Skull", anchor="skull-2", nodes=[
        node("skull-2", "skull"), node("cran", "Cranium", "skull-2"), node("mandible", "mandible", "skull-2"),
        node("teeth", "lower teeth", "mandible"),
    ], highlights=[Highlight(phrase="mandible", node="mandible"), Highlight(phrase="cranium", node="cran")])
    merged = merge_maps(base, extra)
    ids = [n.id for n in merged.nodes]
    assert ids == ["skull", "cranium", "mandible", "teeth"]
    parents = {n.id: n.parent for n in merged.nodes}
    assert parents["mandible"] == "skull" and parents["teeth"] == "mandible"
    assert {h.node for h in merged.highlights} == {"cranium", "mandible"}


def test_long_note_is_read_in_parts_and_highlights_reach_the_end():
    provider = CountingProvider()
    settings = EngineSettings(provider="mock", max_context_chars=700, max_note_sections=6)
    engine = BasicsEngine(provider=provider, settings=settings)
    text = "\n\n".join([PARA] * 4 + ["The hyoid bone sits in the neck below the mandible and anchors the tongue."])
    _, tmap = engine.map_note(note_text=text, subject="Anatomy", title="The skull")
    assert len(provider.parts) > 1
    assert "part 2 of" in provider.parts[1]
    assert "Concepts already mapped" in provider.parts[1]
    assert tmap.nodes and all(h.phrase.lower() in text.lower() for h in tmap.highlights)


def test_note_map_version_marks_old_long_maps_partial(client=None):
    from app.services.notes import map_is_partial
    from app.engine import get_engine

    limit = get_engine().settings.max_context_chars
    long_body = "x " * limit
    assert map_is_partial({"nodes": []}, long_body)
    assert not map_is_partial({"nodes": [], "version": 2}, long_body)
    assert not map_is_partial({"nodes": []}, "short")
    assert not map_is_partial(None, long_body)
