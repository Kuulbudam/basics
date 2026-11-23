// ======================================================================
// concepts.js
// Basics content. A "unit" is one concept explained in four stages by the AI
// engine: Concept, Understanding, Implementation, then a Mastery question.
// Units are loaded from the server when a learner opens them.
// ======================================================================

// Every Basics a learner can open: lesson notes and diagnosed tests.
// { id, kind: 'note'|'test', ref_id, title, course_code, status, percent, concepts: [...] }
let FLOWS = [];

// Units already loaded, keyed by unit id:
// { unit, ui, progress }  (unit = the student view, ui = short form used by the Thread panel)
let UNITS = {};

// Lesson notes visible to the signed-in person (the list, without the full text).
let NOTES = [];

// Full notes already loaded, keyed by note id.
let NOTE_DATA = {};

// The unit a learner is looking at inside a Basics flow.
let basicsState = { flow: null, concept: null, phase: 1, trail: [] };

const PHASE_NAMES = ['Concept', 'Understanding', 'Implementation'];
