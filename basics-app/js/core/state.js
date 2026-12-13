// ======================================================================
// state.js
// Shared app state: who is signed in, which page is showing, and the sidebar menu for each role.
// ======================================================================

const ROLE_LABELS = {
    student: "Student", rogue: "Rogue learner", instructor: "Instructor", admin: "Admin", staff: "Staff", parent: "Parent"
}, DEFAULT_PAGE = {
    student: "dash", rogue: "dash", instructor: "inst", admin: "admin", staff: "sdash", parent: "phome"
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
        ['My courses', 'lcourses'],
        ['Threads', 'notes'],
        ['Upload scripts', 'lscripts'],
        ['My Basics', 'basics'],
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
    // Office staff: built from their roles' permissions at sign-in (js/core/school.js).
    staff: [],
    parent: [
        ['Home', 'phome'],
        ['Fees', 'pfees'],
        ['Report cards', 'pres'],
        ['Notifications', 'alerts'],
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
    pdet: 'prog',
    lcourse: 'lcourses'
};
// Menu items shown below the divider in the sidebar.
const SECONDARY_NAV = ['Notifications', 'Profile', 'Announcements', 'Reports', 'System settings'];
// Each role's main action, shown as the gradient button at the top of the sidebar
// (admins get the Search features box there instead):
// [label, attributes of the button, icon].
const SIDEBAR_ACTION = {
    student: ['Continue learning', "data-v='lecture'", 'cap'],
    rogue: ['Upload a test script', "data-v='lscripts'", 'upload'],
    instructor: ['New assignment', "data-v='tcreate'", 'plus'],
    staff: ['New request', "data-v='sme'", 'plus'],
    parent: ['Pay fees', "data-v='pfees'", 'cash']
};
// Page registry. Every file in /pages adds one entry:  V.pageName = () => "<html>".
const pages = {};

const rootEl = document.documentElement;
