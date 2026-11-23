// ======================================================================
// assessments.js
// Tests and submissions. Filled from the server after sign-in.
// ======================================================================

// [title, course code, kind, status, due label, questions, marks, submitted, enrolled, id]
let TESTS = [];

// [student, course code, test title, submitted label, status, integrity, score label|null, day, id]
let SUBMISSIONS = [];

// The full records from the server (questions, my submission, ...), keyed by id.
let TEST_DATA = {}, SUBMISSION_DATA = {};
