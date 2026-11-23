// ======================================================================
// users.js
// People in the signed-in school. These lists start empty and are filled from
// the server right after sign-in (see core/hydrate.js).
// ======================================================================

// Students: { id, n: name, e: email, l: level, d: department, m: matric number, s: status }
let USERS = [];

// Instructors and admins of the school (administrators only).
let STAFF = [];

// Analysis numbers for each student, keyed by user id (instructors only).
let ANALYTICS = {};

// Which of the instructor's courses each student is in: { userId: ['GET 201', ...] }
let ENROLMENTS = {};

const LEVELS = ['100', '200', '300', '400', '500'];

const emptyAnalytics = () => ({ c: [], acc: 0, t: [0, 0, 0, 0, 0, 0], m: [], mas: 0, note: 0, ns: [], st: 'No data yet', graded: 0 });

const studentAnalytics = u => ANALYTICS[u.id] || emptyAnalytics();

const coursesOfStudent = u => ENROLMENTS[u.id] || [];
