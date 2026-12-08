// ======================================================================
// hydrate.js
// Turns what the server sends into the lists the pages already know how to
// draw. Every page keeps reading the same global lists (USERS, COURSES,
// TESTS, ...); this file is the only place that fills them.
// ======================================================================

let ME = null, SCHOOL = null, DASH = {}, STATS = {}, INSTRUCTORS = [];
// A rogue learner's own courses and uploaded test scripts (see pages/my-courses, pages/my-scripts).
let LEARNER_COURSES = [], LEARNER_SCRIPTS = [];

// ---------------------------------------------------------------- dates
const parseWhen = iso => iso ? new Date(iso) : null;
const fmtDay = iso => { const d = parseWhen(iso); return d ? d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) : 'Not set'; };
const fmtWhen = iso => { const d = parseWhen(iso); return d ? d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) + ', ' + d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) : ''; };
const fmtClock = iso => { const d = parseWhen(iso); return d ? d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }) : ''; };
const dayDiff = iso => { const a = parseWhen(iso); if (!a) return 99; const t = startOfToday(), b = new Date(a.getFullYear(), a.getMonth(), a.getDate()); return Math.round((t - b) / 86400000); };
const groupOf = iso => { const n = dayDiff(iso); return n <= 0 ? 'Today' : n === 1 ? 'Yesterday' : n <= 7 ? 'Last week' : 'Earlier'; };
const shortName = n => { const p = String(n || '').trim().split(/\s+/); return p.length > 1 ? p[0] + ' ' + p[p.length - 1][0] + '.' : (n || ''); };
const initialsOf = n => String(n || '?').trim().split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase();

// ---------------------------------------------------------------- the big one
function hydrate(d) {
    ME = d.me;
    SCHOOL = d.school || null;
    applyInstitution(d);
    if (d.access) {
        applySchoolAccess(d);
        registerRecordPages();
    }
    DASH = d.dashboard || {};
    STATS = d.stats || {};

    const people = d.people || [];
    USERS = people.filter(p => p.role === 'student').map(p => ({
        id: p.id, n: p.name, e: p.email, l: p.level, d: p.department, m: p.matric, s: p.status
    }));
    STAFF = people.filter(p => p.role !== 'student');
    INSTRUCTORS = d.instructors || [];
    ANALYTICS = d.analytics || {};
    ENROLMENTS = d.enrolments || {};

    const courses = d.courses || [];
    SCHOOL_COURSES = courses.map(c => ({
        id: c.id, c: c.code, t: c.title, l: c.instructor, iid: c.instructor_id, n: c.lessons_total,
        s: c.schedule, join: c.join_code, students: c.students, k: c.class_id || '', kn: c.class_name || ''
    }));
    COURSES = ME.role === 'student'
        ? courses.map(c => [c.code, c.title, c.completion || 0, c.lessons_left || 0, DASH.average_mastery || 0, c.id, !!c.earlier, c.lessons_done || 0, c.lessons_total || 0, c.concepts || 0, c.concepts_mastered || 0])
        : [];
    STUDENT_COURSE_CODES = ME.role === 'student' ? courses.filter(c => !c.earlier).map(c => c.code) : [];
    TAUGHT_COURSE_CODES = ME.role === 'instructor' ? courses.map(c => c.code) : [];

    TEST_DATA = {};
    TESTS = (d.tests || []).map(t => {
        TEST_DATA[t.id] = t;
        return [t.title, t.course_code, t.kind, t.status, fmtDay(t.due_at), t.question_count, t.marks, t.submitted, t.enrolled, t.id, t.term || '', t.current_term !== false];
    });

    SUBMISSION_DATA = {};
    SUBMISSIONS = (d.submissions || []).map(s => {
        SUBMISSION_DATA[s.id] = s;
        return [shortName(s.student_name), s.course_code, s.test_title, fmtWhen(s.submitted_at), s.status, s.integrity,
            s.score_label, dayDiff(s.submitted_at), s.id];
    });

    NOTIFICATIONS = (d.notifications || []).map(n => [groupOf(n.created_at), n.title, n.body, fmtClock(n.created_at), n.unread ? 1 : 0, n.id]);
    ANNOUNCEMENTS = d.announcements || [];

    NOTES = d.notes || [];
    FLOWS = d.flows || [];
    LEARNER_COURSES = d.learner_courses || [];
    LEARNER_SCRIPTS = d.learner_scripts || [];
    // Anything loaded earlier may now be out of date.
    UNITS = {};
    NOTE_DATA = {};
}

// Look up helpers used by the pages.
const courseById = id => SCHOOL_COURSES.find(c => c.id === id);
const courseByCode = code => SCHOOL_COURSES.find(c => c.c === code);
const testById = id => TEST_DATA[id];
const unreadCount = () => NOTIFICATIONS.filter(n => n[4]).length;
const learnerCourse = id => LEARNER_COURSES.find(c => c.id === id);
