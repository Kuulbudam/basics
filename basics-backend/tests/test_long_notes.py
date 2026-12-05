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


def test_old_maps_are_marked_for_rereading():
    from app.engine.engine import MAP_VERSION
    from app.services.notes import map_is_partial

    assert map_is_partial({"nodes": []}, "any body")
    assert map_is_partial({"nodes": [], "version": MAP_VERSION - 1}, "any body")
    assert not map_is_partial({"nodes": [], "version": MAP_VERSION}, "any body")
    assert not map_is_partial(None, "any body")


NOTE_WITH_PARTS = (
    "1. Introduction The skull protects the brain. The cranium encloses it. " * 12
    + "2. The jaw The mandible holds the lower teeth and moves at the joint. " * 12
    + "3. The neck The hyoid bone anchors the tongue below the mandible. " * 12
)


def test_model_modules_are_found_in_the_text_and_ordered():
    from app.engine.engine import clean_sections
    from app.engine.schemas import Section

    raw = [
        Section(title="The neck", start="3. The neck The hyoid bone anchors"),
        Section(title="Introduction", start="1. Introduction The skull protects"),
        Section(title="Not in the note", start="this sentence is not in the note at all"),
        Section(title="The jaw", start="2. The jaw   the MANDIBLE holds"),
    ]
    out = clean_sections(NOTE_WITH_PARTS, raw, [])
    assert [s.title for s in out] == ["Introduction", "The jaw", "The neck"]
    assert out[0].at == 0
    assert out == sorted(out, key=lambda s: s.at)
    assert NOTE_WITH_PARTS[out[1].at:].startswith("2. The jaw")


def test_without_model_modules_the_note_is_cut_by_rule_and_titled_by_concepts():
    from app.engine.engine import clean_sections

    import re
    plain = re.sub(r"\d\. ", "", NOTE_WITH_PARTS)        # no numbered headings to follow
    out = clean_sections(plain, [], ["mandible", "hyoid bone", "cranium"])
    assert len(out) >= 2 and out[0].at == 0
    assert all(s.title for s in out)
    assert any(s.title in ("Cranium", "Mandible", "Hyoid bone") for s in out)


def test_note_detail_carries_modules(tmp_path=None):
    from app.services.notes import map_sections

    old = {"anchor": "skull", "nodes": [{"id": "skull", "name": "skull"}, {"id": "m", "name": "mandible"}]}
    assert map_sections(old, NOTE_WITH_PARTS)
    new = {**old, "sections": [{"title": "All", "start": "", "at": 0}]}
    assert map_sections(new, NOTE_WITH_PARTS) == new["sections"]


def test_numbered_headings_become_modules_and_list_items_do_not():
    from app.engine.engine import fallback_sections

    text = (
        "Human Anatomy: Study Notes 1. Introduction & Structural Organization Human anatomy is the study of structure. "
        "The body has six levels: 1. Chemical Level: Atoms combine. 2. Cellular Level: Molecules assemble. "
        + "Filler sentence about anatomy goes here. " * 15
        + "2. Anatomical Terminology Anatomists use a standard position. " + "More filler text. " * 25
        + "3. Body Cavities The dorsal cavity holds the brain. " + "Filler about cavities. " * 20
        + "4. Overview of the Eleven Organ Systems Each organ system contributes structures. " + "Filler. " * 40
    )
    titles = [s.title for s in fallback_sections(text, [])]
    assert titles == [
        "Introduction & Structural Organization", "Anatomical Terminology",
        "Body Cavities", "Overview of the Eleven Organ Systems",
    ]
