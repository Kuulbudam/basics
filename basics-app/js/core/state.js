// ======================================================================
// state.js
// Shared app state: who is signed in, which page is showing, and the sidebar menu for each role.
// ======================================================================

const ROLE_LABELS = {
    student: "Student", rogue: "Rogue learner", instructor: "Instructor", admin: "Admin"
}, DEFAULT_PAGE = {
    student: "dash", rogue: "dash", instructor: "inst", admin: "admin"
};

let currentRole = "student", currentPage = "dash";
// Sidebar menu for each role: [label, page name]. The page name matches a
// key in `V` (see each file in /pages) and a <main id="v-..."> in index.html.
const NAV_ITEMS = {
    student: [
        ['Overview', 'dash'],
        ['Courses', 'courses'],
        ['Basics', 'basics'],
        ['Assignments', 'assign'],
        ['Schedule', 'sched'],
        ['Notifications', 'alerts'],
        ['Profile', 'profile']
    ],
    rogue: [
        ['Overview', 'dash'],
        ['My Basics', 'basics'],
        ['My notes', 'notes'],
        ['Threads', 'lecture'],
        ['Profile', 'profile']
    ],
    instructor: [
        ['Dashboard', 'inst'],
        ['Lectures', 'lectures'],
        ['Class calendar', 'icc'],
        ['Assignments', 'tlist'],
        ['Submissions', 'sublist'],
        ['Upload scripts', 'upl'],
        ['Student progress', 'prog'],
        ['Announcements', 'ann'],
        ['Reports', 'rep'],
        ['Profile', 'profile']
    ],
    admin: [
        ['Dashboard', 'admin'],
        ['User management', 'users'],
        ['Courses', 'acourse'],
        ['Analysis', 'ana'],
        ['System settings', 'sys'],
        ['Profile', 'profile']
    ]
};
// Pages that are "inside" another menu item keep that item highlighted.
// Example: while taking a quiz, the "Assignments" menu item stays active.
const PARENT_PAGE = {
    content: 'lectures',
    quiz: 'assign',
    theory: 'assign',
    subm: 'sublist',
    acform: 'acourse',
    pdet: 'prog'
};
// Page registry. Every file in /pages adds one entry:  V.pageName = () => "<html>".
const pages = {};

const rootEl = document.documentElement;
