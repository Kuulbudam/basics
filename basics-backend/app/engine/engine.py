"""The Basics engine.

Public surface
--------------
map_note(...)          note text      -> exploded view (TopicMap) + highlights
explode_question(...)  question text  -> exploded view of the question
build_unit(...)        concept        -> BasicsUnit (concept, understanding,
                                         implementation, mastery challenge)
open_concept(...)      Basics Thread click: runs the engine again for a concept
grade_mastery(...)     student answer -> graded against the hidden answer key
analyze_reasoning(...) student script -> step-by-step reasoning analysis

All model traffic goes through `self.provider`, so switching from a local MLX
server to a hosted API is a configuration change (see settings.py)."""

import hashlib
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

from app.ai.parser import _validate_reasoning_consistency
from app.engine import prompts as P
from app.engine import quality
from app.engine.quality import MAX_EVIDENCE_CHARS, MAX_NAME_WORDS
from app.engine.json_utils import extract_json
from app.engine.providers import LLMRequest, ProviderError, get_provider
from app.engine.schemas import (
    BasicsUnit,
    ChoiceDiagnosis,
    ChoiceItem,
    CriterionResult,
    GradeLLM,
    Highlight,
    ImplementationStage,
    KidRef,
    MasteryChallenge,
    MasteryGrade,
    Relation,
    Section,
    TopicMap,
    UnderstandingStage,
    ConceptStage,
    UnitCore,
    slug,
)
from app.engine.settings import EngineSettings
from app.schemas.reasoning import ReasoningAnalysis, StudentAttempt

logger = logging.getLogger("basics.engine")

NOTE_MIN_CHARS = 40
# Bump when the way notes are mapped changes, so notes mapped the old way can
# be read again (see app/services/notes.py, MAP_VERSION).
MAP_VERSION = 3


def split_sections(text: str, size: int, limit: int) -> list[str]:
    """Cut a long note into parts of at most `size` characters, at paragraph
    breaks where possible, else at sentence ends, else at spaces. At most
    `limit` parts; anything past them is not read."""
    text = (text or "").strip()
    if len(text) <= size:
        return [text] if text else []

    pieces: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            pieces.append(para)
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", para):
            while len(sentence) > size:
                cut = sentence.rfind(" ", 0, size)
                cut = cut if cut > size // 2 else size
                pieces.append(sentence[:cut])
                sentence = sentence[cut:].strip()
            if sentence:
                pieces.append(sentence)

    sections: list[str] = []
    current = ""
    for piece in pieces:
        joiner = "\n\n" if current else ""
        if len(current) + len(joiner) + len(piece) <= size:
            current += joiner + piece
        else:
            if current:
                sections.append(current)
            current = piece
        if len(sections) >= limit:
            break
    if current and len(sections) < limit:
        sections.append(current)
    return sections[:limit]


MAX_SECTIONS = 14
_SECTION_TARGET = 1500          # characters per module when the engine has to guess


def _find_start(text: str, start: str, after: int = 0) -> int:
    """Offset of `start` (first words of a module) in text, ignoring case and
    spacing; -1 when it is not there."""
    words = re.findall(r"\S+", start or "")[:8]
    if len(words) < 2:
        return -1
    pattern = re.compile(r"\s+".join(re.escape(w) for w in words), re.IGNORECASE)
    found = pattern.search(text, after) or pattern.search(text)
    return found.start() if found else -1


_HEADING = re.compile(r"(?:^|(?<=[\s.!?)]))(\d{1,2})\.\s+(?=[A-Z])")
_CONNECTORS = {"of", "the", "and", "&", "in", "to", "vs", "vs.", "for", "a", "an", "on", "with", "/", "-"}


def numbered_headings(text: str) -> list[Section]:
    """The note's own numbered headings ("1. Introduction & Structural
    Organization Human anatomy is ...") as modules. Numbered list items inside
    the text ("2. Cellular Level: ...") are skipped: they end in a colon or
    sit too close to the previous heading."""
    found: list[Section] = []
    expected, last_at = 1, -10_000
    for match in _HEADING.finditer(text or ""):
        number = int(match.group(1))
        if number != expected or match.start() - last_at < 400:
            continue
        words = text[match.end():match.end() + 140].split()
        title: list[str] = []
        caps, seen_lower = 0, False
        for index, word in enumerate(words[:9]):
            bare = word.strip(",;")
            if bare.endswith(":"):
                title = []
                break                       # "Chemical Level:" is a list item, not a heading
            is_cap = bare[:1].isupper()
            if index == 0:
                title.append(bare)
            elif is_cap and seen_lower:
                break                       # sentence-case title over; the text starts
            elif bare.lower() in _CONNECTORS:
                title.append(bare)
            elif is_cap:
                caps += 1
                title.append(bare)
            elif caps:
                title = title[:-1]          # Title Case title: its last capital word starts the text
                break
            else:
                seen_lower = True
                title.append(bare)
        while title and title[-1].lower() in _CONNECTORS:
            title.pop()
        if not title:
            continue
        found.append(Section(title=" ".join(title)[:60], start=text[match.start():match.start() + 60], at=match.start()))
        expected, last_at = number + 1, match.start()
    return found if len(found) >= 2 else []


def fallback_sections(text: str, names: list[str]) -> list[Section]:
    """Modules when the model gave none: the note's own numbered headings if it
    has them, else parts of about _SECTION_TARGET characters cut at sentence
    ends, each titled by the first key concept it mentions."""
    text = text or ""
    headed = numbered_headings(text)
    if headed:
        if headed[0].at > 0:
            if headed[0].at < 400:
                headed[0] = headed[0].model_copy(update={"at": 0})
            else:
                headed.insert(0, Section(title="Overview", start=text[:60], at=0))
        return headed[:MAX_SECTIONS]
    cuts = [0]
    for match in re.finditer(r"(?<=[.!?])\s+|\n\s*\n", text):
        if match.end() - cuts[-1] >= _SECTION_TARGET and len(text) - match.end() > _SECTION_TARGET // 3:
            cuts.append(match.end())
    cuts = cuts[:MAX_SECTIONS]
    lowered = text.lower()
    sections, used = [], set()
    for i, at in enumerate(cuts):
        end = cuts[i + 1] if i + 1 < len(cuts) else len(text)
        title = next(
            (n for n in names if n.lower() not in used and 0 <= lowered.find(n.lower(), at) < end),
            None,
        )
        if title:
            used.add(title.lower())
        title = (title[:1].upper() + title[1:]) if title else f"Part {i + 1}"
        sections.append(Section(title=title, start=text[at:at + 60], at=at))
    return sections


def clean_sections(text: str, raw: list[Section], names: list[str]) -> list[Section]:
    """Keep modules whose first words really occur in the note, in reading
    order, with the first one starting at the start of the note."""
    found: list[Section] = []
    after = 0
    for section in raw:
        title = " ".join((section.title or "").split())[:60]
        at = _find_start(text, section.start, after)
        if not title or at < 0:
            continue
        found.append(Section(title=title, start=text[at:at + 60], at=at))
        after = at
    found.sort(key=lambda s: s.at)
    tidy: list[Section] = []
    for section in found:
        if tidy and section.at - tidy[-1].at < 120:
            continue                    # two modules on the same spot
        tidy.append(section)
    if len(tidy) < 2 and len(text) > 2 * _SECTION_TARGET:
        return fallback_sections(text, names)
    if not tidy:
        return fallback_sections(text, names)
    if tidy[0].at > 0:
        tidy[0] = tidy[0].model_copy(update={"at": 0, "start": text[:60]})
    return tidy[:MAX_SECTIONS]


def merge_maps(base: TopicMap, extra: TopicMap) -> TopicMap:
    """Fold the map of a later part of a note into the map of the first part.
    Concepts already known keep their first id; the part's own anchor (and any
    root) hangs under the note's anchor."""
    have: dict[str, str] = {}
    for node in base.nodes:
        have[slug(node.name)] = node.id
        have[slug(node.id)] = node.id

    remap: dict[str, str] = {}
    added = []
    for node in extra.nodes:
        if node.id == extra.anchor or node.parent is None:
            known = have.get(slug(node.name))
            remap[node.id] = known or base.anchor
            if known or node.id == extra.anchor:
                continue
        key = slug(node.name)
        if key in have:
            remap[node.id] = have[key]
            continue
        new_id = slug(node.id) or key
        while new_id in have.values():
            new_id += "-b"
        remap[node.id] = new_id
        have[key] = new_id
        have[slug(new_id)] = new_id
        added.append(node.model_copy(update={"id": new_id}))

    def fix(ref: str | None) -> str | None:
        if not ref:
            return ref
        return remap.get(ref) or have.get(slug(ref)) or ref

    added = [
        node.model_copy(update={
            "parent": fix(node.parent) or base.anchor,
            "relations": [r.model_copy(update={"target": fix(r.target)}) for r in node.relations],
        })
        for node in added
    ]
    highlights = [h.model_copy(update={"node": fix(h.node)}) for h in extra.highlights]
    return base.model_copy(update={
        "nodes": list(base.nodes) + added,
        "highlights": list(base.highlights) + highlights,
        "sections": list(base.sections) + list(extra.sections),
    })
MIN_ANSWER_CHARS = 15


class EngineError(RuntimeError):
    """kind: not_found | invalid | provider | engine.
    transient: True when trying again later may work (AI busy, network)."""

    def __init__(self, message: str, kind: str = "engine", transient: bool = False):
        super().__init__(message)
        self.kind = kind
        self.transient = transient


# At most this many AI calls run at once in one process; the rest wait their turn.
_AI_SLOTS = threading.BoundedSemaphore(max(1, int(os.getenv("BASICS_AI_MAX_CONCURRENCY", "8"))))
_AI_WAIT = float(os.getenv("BASICS_AI_QUEUE_SECONDS", "90"))



class LRUStore:
    """Thread-safe in-memory store. In the app-backend phase this is replaced
    by a database table keyed by the same ids."""

    def __init__(self, max_items: int):
        self._items: OrderedDict[str, Any] = OrderedDict()
        self._lock = threading.Lock()
        self._max = max_items

    def get(self, key: str):
        with self._lock:
            if key not in self._items:
                return None
            self._items.move_to_end(key)
            return self._items[key]

    def put(self, key: str, value) -> None:
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self._max:
                self._items.popitem(last=False)


@dataclass
class UnitRequest:
    concept: str
    subject: str
    mode: str = "note"                       # note | failure | question
    context: str = ""                        # note text or question text
    up: str = ""
    trail: list[str] = field(default_factory=list)
    ctx_override: str | None = None
    failure: dict | None = None              # student_work, error_description ...
    refresh: bool = False                    # ignore the cache
    scope: str = ""                          # tenant salt: keeps ids unique per school/user


def _digest(*parts: str, size: int = 16) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8"), usedforsecurity=False).hexdigest()[:size]


def _sentence_about(text: str, name: str) -> str | None:
    """One sentence of `text`, word for word, that mentions `name`."""
    key = name.strip().lower()

    for sentence in re.split(r"(?<=[.!?])\s+", text):
        sentence = sentence.strip()

        if key and key in sentence.lower() and len(sentence) <= MAX_EVIDENCE_CHARS:
            return sentence

    return None


def _short(message: str, limit: int = 600) -> str:
    message = re.sub(r"For further information visit \S+", "", message)
    return " ".join(message.split())[:limit]


class BasicsEngine:
    def __init__(
        self,
        provider=None,
        settings: EngineSettings | None = None,
    ):
        self.settings = settings or EngineSettings.from_env()
        self.provider = provider or get_provider(self.settings)
        self.units = LRUStore(self.settings.cache_items)
        self.notes = LRUStore(max(64, self.settings.cache_items // 4))
        self.answers = LRUStore(int(os.getenv("BASICS_ANSWER_CACHE", "2000")))
        self._schemas: dict[type, dict | None] = {}

    # ------------------------------------------------------------------
    # Core call: send, parse, validate, quality-check, retry with feedback
    # ------------------------------------------------------------------

    def _schema(self, model_cls) -> dict | None:
        if model_cls not in self._schemas:
            try:
                self._schemas[model_cls] = model_cls.model_json_schema()
            except Exception:
                self._schemas[model_cls] = None
        return self._schemas[model_cls]

    def _call(
        self,
        task: str,
        model_cls,
        prompt: tuple[str, str],
        payload: dict,
        checks: Callable[[Any], list[str]] | None = None,
    ) -> tuple[Any, list[str]]:
        system, user = prompt
        schema = self._schema(model_cls)
        # Answers the model already gave, so a job retried after "AI busy" carries
        # on where it stopped instead of asking every question again.
        answer_key = _digest(task, self.provider.name, str(getattr(self.provider, "model", "")), system, user, model_cls.__name__)
        remembered = self.answers.get(answer_key)
        if remembered is not None:
            return remembered.model_copy(deep=True), []

        feedback = None
        last_obj = None
        last_problems: list[str] = []
        last_error = "no answer"

        for attempt in range(self.settings.max_retries + 1):
            message = user

            if feedback:
                message = (
                    f"{user}\n\nYOUR PREVIOUS ANSWER WAS REJECTED:\n{feedback}\n"
                    "Return the corrected JSON object only."
                )

            request = LLMRequest(
                task=task,
                system=system,
                user=message,
                payload=payload,
                schema=schema,
                max_tokens=self.settings.max_tokens,
                temperature=self.settings.temperature,
            )

            started = time.time()

            if not _AI_SLOTS.acquire(timeout=_AI_WAIT):
                raise EngineError("The AI service is busy. Try again in a minute.", kind="provider", transient=True)
            try:
                raw = self.provider.complete(request)
            except ProviderError as exc:
                raise EngineError(
                    str(exc), kind="provider", transient=getattr(exc, "transient", True)
                ) from exc
            finally:
                _AI_SLOTS.release()

            try:
                obj = model_cls.model_validate(extract_json(raw))
            except ValueError as exc:
                feedback = last_error = _short(str(exc))
                logger.warning(
                    "task=%s attempt=%d rejected (%s) in %.1fs",
                    task, attempt + 1, last_error, time.time() - started,
                )
                continue

            problems = checks(obj) if checks else []

            if not problems:
                logger.info(
                    "task=%s attempt=%d ok in %.1fs",
                    task, attempt + 1, time.time() - started,
                )
                self.answers.put(answer_key, obj.model_copy(deep=True))
                return obj, []

            last_obj, last_problems = obj, problems
            feedback = " ".join(problems)
            logger.warning(
                "task=%s attempt=%d quality problems: %s",
                task, attempt + 1, feedback,
            )

        if last_obj is not None:
            return last_obj, [f"{task}: {problem}" for problem in last_problems]

        raise EngineError(
            f"The model could not produce a valid {task} answer: {last_error}",
            kind="invalid",
        )

    def _parallel(self, jobs: list[Callable[[], Any]]) -> list[Any]:
        if self.settings.workers <= 1 or len(jobs) == 1:
            return [job() for job in jobs]

        with ThreadPoolExecutor(
            max_workers=min(self.settings.workers, len(jobs))
        ) as pool:
            futures = [pool.submit(job) for job in jobs]
            return [future.result() for future in futures]

    # ------------------------------------------------------------------
    # Reasoning analysis (test mode)
    # ------------------------------------------------------------------

    def analyze_reasoning(
        self,
        *,
        subject: str,
        question_number: int,
        question_text: str,
        student_attempt: StudentAttempt,
    ) -> ReasoningAnalysis:
        payload = {
            "subject": subject,
            "question_number": question_number,
            "question": question_text,
            "student_attempt": student_attempt.model_dump(),
        }

        def checks(analysis: ReasoningAnalysis) -> list[str]:
            # Repair what code can repair, then validate what it cannot.
            analysis.question_number = question_number
            invalid = [s.step_number for s in analysis.errors if not s.valid]
            analysis.first_invalid_step = min(invalid) if invalid else None

            try:
                _validate_reasoning_consistency(analysis)
            except ValueError as exc:
                return [str(exc)]
            return []

        analysis, warnings = self._call(
            "analyze_reasoning",
            ReasoningAnalysis,
            P.reasoning_prompt(payload),
            payload,
            checks,
        )

        if warnings:
            raise EngineError(
                "The reasoning analysis was inconsistent: " + "; ".join(warnings),
                kind="invalid",
            )

        return analysis

    def diagnose_choices(self, *, subject: str, items: list[dict]) -> dict[int, ChoiceItem]:
        """One call for every multiple-choice question in a submission.

        For each question: the concept it tests, and for a wrong choice the
        concept the chosen option shows the student has misunderstood."""
        if not items:
            return {}
        payload = {"subject": subject, "items": items}
        wanted = {int(i["number"]): i for i in items}

        def checks(result: ChoiceDiagnosis) -> list[str]:
            problems = []
            got = {it.number for it in result.items}
            missing = sorted(set(wanted) - got)
            if missing:
                problems.append(f"Return one item for every question; missing {missing}.")
            for it in result.items:
                src = wanted.get(it.number)
                if src is None:
                    continue
                for label, name in (("question_concept", it.question_concept), ("misconception", it.misconception)):
                    if name and len(name.split()) > MAX_NAME_WORDS + 3:
                        problems.append(f"Question {it.number}: {label} must be a short concept name, not a sentence.")
                if not src["correct"] and not (it.misconception or "").strip():
                    problems.append(f"Question {it.number} was answered wrongly: name the misconception.")
            return problems

        result, _warnings = self._call(
            "diagnose_choices", ChoiceDiagnosis, P.choice_prompt(payload), payload, checks,
        )
        return {it.number: it for it in result.items if it.number in wanted}

    def mark_written(self, *, subject: str, question: str, criteria: list, answer: str) -> list[CriterionResult]:
        """Suggest marks for a written answer: one result per marking-guide point."""
        payload = {"subject": subject, "question": question, "criteria": criteria, "answer": answer[:8000]}

        def checks(graded: GradeLLM) -> list[str]:
            if len(graded.criteria) != len(criteria):
                return [f"Return exactly {len(criteria)} criteria results, one per guide point, in order."]
            return []

        graded, warnings = self._call("mark_written", GradeLLM, P.mark_prompt(payload), payload, checks)
        if warnings:
            raise EngineError("; ".join(warnings), kind="invalid")
        return graded.criteria

    # ------------------------------------------------------------------
    # Units: the four stages for one concept
    # ------------------------------------------------------------------

    def unit_id_for(self, req: UnitRequest) -> str:
        """The id a unit for this request has (stable across processes and restarts)."""
        return self._unit_id(req)

    def _unit_id(self, req: UnitRequest) -> str:
        failure = req.failure or {}
        return _digest(
            P.PROMPT_VERSION,
            self.settings.strategy,
            self.provider.name,
            req.scope,
            req.mode,
            req.subject.lower(),
            req.concept.strip().lower(),
            _digest(req.context, size=12),
            _digest(
                str(failure.get("student_work", "")),
                str(failure.get("error_description", "")),
                size=8,
            ),
        )

    def _stage_payload(self, req: UnitRequest) -> dict:
        return {
            "concept": req.concept.strip(),
            "subject": req.subject,
            "mode": req.mode,
            "context": req.context[: self.settings.max_context_chars],
            "up": req.up,
            "trail": req.trail,
            "failure": req.failure,
        }

    @staticmethod
    def _check_core(core: UnitCore) -> list[str]:
        return (
            quality.check_concept(core.concept_stage)
            + quality.check_understanding(core.understanding_stage)
            + quality.check_implementation(core.implementation_stage)
            + quality.check_mastery(core.mastery)
        )

    def build_unit(self, req: UnitRequest) -> BasicsUnit:
        if not req.concept.strip():
            raise EngineError("A concept name is required.", kind="invalid")

        unit_id = self._unit_id(req)

        if not req.refresh:
            cached = self.units.get(unit_id)
            if cached is not None:
                return cached.model_copy(
                    update={"trail": req.trail, "up": req.up or cached.up}
                )

        payload = self._stage_payload(req)
        warnings: list[str] = []

        if self.settings.strategy == "single":
            core, warnings = self._call(
                "unit_full", UnitCore, P.unit_full_prompt(payload),
                payload, self._check_core,
            )
            concept_stage = core.concept_stage
            understanding = core.understanding_stage
            implementation = core.implementation_stage
            mastery = core.mastery

        else:
            results = self._parallel([
                lambda: self._call(
                    "stage_concept", ConceptStage, P.concept_prompt(payload),
                    payload, quality.check_concept,
                ),
                lambda: self._call(
                    "stage_understanding", UnderstandingStage,
                    P.understanding_prompt(payload), payload,
                    quality.check_understanding,
                ),
                lambda: self._call(
                    "stage_implementation", ImplementationStage,
                    P.implementation_prompt(payload), payload,
                    quality.check_implementation,
                ),
            ])

            (concept_stage, w1), (understanding, w2), (implementation, w3) = results

            mastery_payload = {
                **payload,
                "system": {
                    "functioning_system": implementation.functioning_system,
                    "system_components": implementation.system_components,
                    "concept_role": implementation.concept_role,
                },
            }

            mastery, w4 = self._call(
                "stage_mastery", MasteryChallenge,
                P.mastery_prompt(mastery_payload), mastery_payload,
                quality.check_mastery,
            )

            warnings = w1 + w2 + w3 + w4

        kids: list[KidRef] = []
        seen = {slug(req.concept)}

        for part in concept_stage.parts:
            key = slug(part.name)
            if key and key not in seen and len(kids) < 6:
                seen.add(key)
                kids.append(part)

        unit = BasicsUnit(
            unit_id=unit_id,
            concept=req.concept.strip(),
            subject=req.subject,
            mode=req.mode,
            ctx=req.ctx_override or concept_stage.in_context,
            up=req.up,
            trail=req.trail,
            concept_stage=concept_stage,
            understanding_stage=understanding,
            implementation_stage=implementation,
            mastery=mastery,
            kids=kids,
            warnings=warnings,
            provider=self.provider.name,
            model=getattr(self.provider, "model", ""),
        )

        self.units.put(unit_id, unit)
        return unit

    def build_units(self, requests: list[UnitRequest]) -> list[BasicsUnit]:
        return self._parallel(
            [lambda r=r: self.build_unit(r) for r in requests]
        )

    def get_unit(self, unit_id: str) -> BasicsUnit | None:
        return self.units.get(unit_id)

    # ------------------------------------------------------------------
    # Exploded views
    # ------------------------------------------------------------------

    def _clean_map(
        self,
        raw: TopicMap,
        text: str,
        subject: str,
        kind: str,
        warnings: list[str] | None = None,
        max_nodes: int | None = None,
    ) -> TopicMap:
        """Make a model-written map safe: unique slug ids, valid parents and
        relations, no cycles, no sentence-shaped nodes, one-sentence verbatim
        evidence and verbatim highlights only."""

        warnings = list(warnings or [])

        idmap: dict[str, str] = {}
        nodes = []
        used_ids: set[str] = set()

        for node in raw.nodes:
            node_id = slug(node.id) or slug(node.name)

            if not node_id or node_id in used_ids:
                continue

            used_ids.add(node_id)
            idmap[node.id] = node_id
            idmap[slug(node.name)] = node_id
            idmap[node_id] = node_id
            nodes.append(node.model_copy(update={"id": node_id}))

            if len(nodes) >= (max_nodes or self.settings.max_map_nodes):
                break

        if not nodes:
            raise EngineError("The model returned an empty map.", kind="invalid")

        valid_ids = {node.id for node in nodes}

        def resolve(ref: str | None) -> str | None:
            if not ref:
                return None
            found = idmap.get(ref) or idmap.get(slug(ref))
            return found if found in valid_ids else None

        anchor_id = resolve(raw.anchor) or nodes[0].id

        # Small models sometimes return whole sentences as node names.
        # A sentence is not a concept a student can open, so drop it.
        sentence_ids = {
            node.id for node in nodes
            if node.id != anchor_id and len(node.name.split()) > MAX_NAME_WORDS
        }

        if sentence_ids:
            valid_ids.difference_update(sentence_ids)
            nodes = [node for node in nodes if node.id in valid_ids]
            warnings.append(
                f"map: removed {len(sentence_ids)} node(s) whose names were "
                "sentences, not concepts."
            )

        normalized_text = " ".join(text.split()).lower()
        cleaned = []

        for node in nodes:
            parent = resolve(node.parent)

            if node.id == anchor_id:
                parent = None
            elif parent is None or parent == node.id:
                parent = anchor_id

            relations = []
            seen_relations: set[tuple[str, str]] = set()

            for relation in node.relations:
                target = resolve(relation.target)
                key = (target or "", relation.kind.lower())

                if target and target != node.id and key not in seen_relations:
                    seen_relations.add(key)
                    relations.append(
                        Relation(
                            target=target,
                            kind=relation.kind,
                            explanation=relation.explanation,
                        )
                    )

            evidence = None

            if node.evidence:
                candidate = " ".join(node.evidence.split())

                if candidate.lower() in normalized_text:
                    if len(candidate) <= MAX_EVIDENCE_CHARS:
                        evidence = node.evidence.strip()
                    else:
                        # The model pasted (most of) the whole material.
                        evidence = _sentence_about(text, node.name)

            cleaned.append(
                node.model_copy(
                    update={
                        "parent": parent,
                        "relations": relations,
                        "evidence": evidence,
                    }
                )
            )

        # Break parent cycles.
        parents = {node.id: node.parent for node in cleaned}

        for node in cleaned:
            seen_chain: set[str] = set()
            current = node.id

            while current is not None and current not in seen_chain:
                seen_chain.add(current)
                current = parents.get(current)

            if current is not None:
                node.parent = anchor_id
                parents[node.id] = anchor_id

        # Highlights: only phrases that really occur in the note.
        highlights: list[Highlight] = []
        ids = {node.id for node in cleaned}
        used_phrases: set[str] = set()
        lowered = text.lower()

        def add_highlight(phrase: str, node_id: str | None) -> None:
            key = (phrase or "").strip().lower()

            if not key or key in used_phrases or node_id not in ids:
                return

            index = lowered.find(key)

            if index == -1:
                return

            used_phrases.add(key)
            highlights.append(
                Highlight(phrase=text[index:index + len(key)], node=node_id)
            )

        if kind == "note":
            for highlight in raw.highlights:
                add_highlight(highlight.phrase, resolve(highlight.node))

            for node in cleaned:
                add_highlight(node.name, node.id)

        return TopicMap(
            kind=kind,
            topic=raw.topic,
            subject=subject,
            anchor=anchor_id,
            lineage=raw.lineage[:3],
            nodes=cleaned,
            highlights=highlights,
            sections=(
                clean_sections(text, raw.sections, [n.name for n in cleaned if n.id != anchor_id])
                if kind == "note" else []
            ),
            warnings=warnings,
        )

    def map_note(
        self,
        *,
        note_text: str,
        subject: str,
        title: str | None = None,
        scope: str = "",
    ) -> tuple[str, TopicMap]:
        text = (note_text or "").strip()

        if len(text) < NOTE_MIN_CHARS:
            raise EngineError(
                f"The note is too short (minimum {NOTE_MIN_CHARS} characters).",
                kind="invalid",
            )

        note_id = _digest(
            P.PROMPT_VERSION, f"map{MAP_VERSION}", scope, subject, title or "", text, size=12
        )
        cached = self.notes.get(note_id)

        if cached is not None:
            return note_id, cached["map"]

        # A long note is read in parts: the first part sets the main concept,
        # each later part adds the concepts and highlights it introduces.
        sections = split_sections(
            text, self.settings.max_context_chars, self.settings.max_note_sections
        )
        payload = {
            "kind": "note",
            "subject": subject,
            "title": title,
            "text": sections[0],
            "max_nodes": self.settings.max_map_nodes,
            "part": (1, len(sections)) if len(sections) > 1 else None,
        }

        raw, map_warnings = self._call(
            "topic_map", TopicMap, P.topic_map_prompt(payload),
            payload, quality.check_map,
        )

        anchor_name = next((n.name for n in raw.nodes if n.id == raw.anchor), raw.topic)
        for number, section in enumerate(sections[1:], start=2):
            part_payload = {
                "kind": "note",
                "subject": subject,
                "title": title,
                "text": section,
                "max_nodes": self.settings.max_map_nodes,
                "anchor_hint": anchor_name,
                "known": [n.name for n in raw.nodes],
                "part": (number, len(sections)),
            }
            try:
                part, part_warnings = self._call(
                    "topic_map", TopicMap, P.topic_map_prompt(part_payload),
                    part_payload, quality.check_map,
                )
            except EngineError as exc:
                if getattr(exc, "transient", False):
                    raise
                map_warnings.append(f"map: part {number} of the note could not be read ({exc}).")
                continue
            map_warnings.extend(part_warnings)
            raw = merge_maps(raw, part)

        if len(text) > sum(len(x) for x in sections) + 2 * len(sections):
            map_warnings.append("map: the note is longer than the engine reads; the end was skipped.")

        topic_map = self._clean_map(
            raw, text, subject, "note", map_warnings,
            max_nodes=self.settings.max_note_nodes if len(sections) > 1 else None,
        )
        self.notes.put(
            note_id,
            {"map": topic_map, "text": text, "subject": subject, "scope": scope},
        )

        return note_id, topic_map

    def explode_question(
        self,
        *,
        question_text: str,
        subject: str,
        anchor_hint: str | None = None,
    ) -> TopicMap:
        payload = {
            "kind": "question",
            "subject": subject,
            "title": None,
            "text": question_text[: self.settings.max_context_chars],
            "max_nodes": self.settings.max_map_nodes,
            "anchor_hint": anchor_hint,
        }

        raw, map_warnings = self._call(
            "topic_map", TopicMap, P.topic_map_prompt(payload),
            payload, quality.check_map,
        )

        return self._clean_map(
            raw, question_text, subject, "question", map_warnings
        )

    # ------------------------------------------------------------------
    # Basics Thread: every click runs the engine again
    # ------------------------------------------------------------------

    def note_request(
        self,
        *,
        note_id: str,
        concept: str,
        trail: list[str] | None = None,
    ) -> UnitRequest:
        """Build the UnitRequest for one concept of a mapped note."""

        record = self.notes.get(note_id)

        if record is None:
            raise EngineError(
                "Unknown note_id. Map the note first.", kind="not_found"
            )

        topic_map: TopicMap = record["map"]
        by_id = {node.id: node for node in topic_map.nodes}
        by_name = {node.name.lower(): node for node in topic_map.nodes}

        def lookup(ref: str):
            return by_id.get(slug(ref)) or by_name.get((ref or "").strip().lower())

        node = lookup(concept)
        name = node.name if node else concept.strip()

        trail_names = []
        for item in trail or []:
            found = lookup(item)
            trail_names.append(found.name if found else item.strip())

        if node is not None and node.id == topic_map.anchor:
            up = " \u203a ".join(topic_map.lineage)
        elif node is not None and node.parent in by_id:
            up = by_id[node.parent].name
        elif trail_names:
            up = trail_names[-1]
        else:
            up = by_id[topic_map.anchor].name

        if not trail_names or trail_names[-1].lower() != name.lower():
            trail_names = trail_names + [name]

        return UnitRequest(
            concept=name,
            subject=record["subject"],
            mode="note",
            context=record["text"],
            up=up,
            trail=trail_names,
            scope=record.get("scope", ""),
        )

    def open_concept(
        self,
        *,
        note_id: str,
        concept: str,
        trail: list[str] | None = None,
    ) -> BasicsUnit:
        return self.build_unit(
            self.note_request(note_id=note_id, concept=concept, trail=trail)
        )

    # ------------------------------------------------------------------
    # Rehydration: lets a database-backed app restore state after a restart
    # ------------------------------------------------------------------

    def register_unit(self, unit: BasicsUnit) -> None:
        self.units.put(unit.unit_id, unit)

    def register_note(self, note_id: str, record: dict) -> None:
        self.notes.put(note_id, record)

    def get_note(self, note_id: str) -> dict | None:
        return self.notes.get(note_id)

    # ------------------------------------------------------------------
    # Mastery grading
    # ------------------------------------------------------------------

    def grade_mastery(self, *, unit_id: str, answer: str) -> MasteryGrade:
        unit = self.units.get(unit_id)

        if unit is None:
            raise EngineError("Unknown unit_id.", kind="not_found")

        rubric = unit.mastery.rubric
        answer = (answer or "").strip()

        if len(answer) < MIN_ANSWER_CHARS:
            return MasteryGrade(
                unit_id=unit_id,
                score=0.0,
                mastered=False,
                criteria=[
                    CriterionResult(
                        criterion=item.criterion,
                        met=False,
                        comment="No answer to assess.",
                    )
                    for item in rubric
                ],
                feedback=(
                    "Write a fuller answer: say what was removed, how its "
                    "absence caused the result, and prove how restoring it "
                    "fixes the system."
                ),
            )

        payload = {
            "scenario": unit.mastery.scenario,
            "observed_result": unit.mastery.observed_result,
            "question": unit.mastery.question,
            "answer_key": unit.mastery.answer_key.model_dump(),
            "rubric": [item.model_dump() for item in rubric],
            "answer": answer[:4000],
        }

        def checks(graded: GradeLLM) -> list[str]:
            if len(graded.criteria) != len(rubric):
                return [
                    f"Return exactly {len(rubric)} criteria results, one per "
                    "rubric line, in the same order."
                ]
            return []

        graded, warnings = self._call(
            "grade_mastery", GradeLLM, P.grade_prompt(payload), payload, checks
        )

        results = []

        for index, item in enumerate(rubric):
            if index < len(graded.criteria):
                source = graded.criteria[index]
                results.append(
                    CriterionResult(
                        criterion=item.criterion,
                        met=source.met,
                        evidence=source.evidence,
                        comment=source.comment,
                    )
                )
            else:
                results.append(
                    CriterionResult(
                        criterion=item.criterion,
                        met=False,
                        comment="Not assessed.",
                    )
                )

        total = sum(item.weight for item in rubric)
        earned = sum(
            item.weight for item, result in zip(rubric, results) if result.met
        )
        score = round(earned / total, 3) if total else 0.0

        essentials_met = all(
            result.met
            for item, result in zip(rubric, results)
            if item.weight == 3
        )

        return MasteryGrade(
            unit_id=unit_id,
            score=score,
            mastered=score >= self.settings.mastery_pass and essentials_met,
            criteria=results,
            feedback=graded.feedback,
            misconceptions=graded.misconceptions,
            warnings=warnings,
        )


# ----------------------------------------------------------------------
# Shared instance used by the API
# ----------------------------------------------------------------------

_engine: BasicsEngine | None = None
_engine_lock = threading.Lock()


def get_engine() -> BasicsEngine:
    global _engine

    with _engine_lock:
        if _engine is None:
            _engine = BasicsEngine()
        return _engine


def set_engine(engine: "BasicsEngine | None") -> None:
    """Use this engine instance everywhere (tests and the demo seeder)."""
    global _engine

    with _engine_lock:
        _engine = engine


def reset_engine() -> None:
    """Drop the shared instance (used by tests after changing env vars)."""
    global _engine

    with _engine_lock:
        _engine = None
