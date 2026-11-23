// ======================================================================
// courses.js
// Courses, class times and the function that lists upcoming classes.
// The lists start empty and are filled from the server after sign-in.
// ======================================================================

// A student's courses: [code, title, completion %, lessons left, mastery %, id]
let COURSES = [];

// Every course of the school (or the ones an instructor teaches):
// { id, c: code, t: title, l: instructor, iid: instructor id, n: lessons, s: [[day, time, room]], join, students }
let SCHOOL_COURSES = [];

const DAY_NAMES = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
let STUDENT_COURSE_CODES = [], TAUGHT_COURSE_CODES = [];
const NOTE_ASSIGNMENTS = {};

// Class changes made on the Class calendar page (kept in this browser only).
const EXTRA_CLASSES = [], CLASS_CHANGES = {};
let extraClassCount = 0;

// Today at midnight, used as the start of the two-week window.
const startOfToday = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };

const upcomingClasses = codes => {
    const o = [], start = startOfToday();
    for (let i = 0; i < 28; i++) {
        const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i), dn = DAY_NAMES[d.getDay()];
        SCHOOL_COURSES.forEach(c => {
            if (codes && !codes.includes(c.c))
                return;
            c.s.forEach(s => {
                if (s[0] === dn) {
                    const id = c.c + '@' + d.getTime() + s[1], x = CLASS_CHANGES[id] || {};
                    if (!x.del)
                        o.push({
                            id, d: x.d || d, k: id, c: c.c, t: c.t, time: x.time || s[1], room: x.room !== undefined ? x.room : s[2]
                        });
                }
            });
        });
    }
    EXTRA_CLASSES.forEach(e => {
        const x = CLASS_CHANGES[e.id] || {};
        if ((!codes || codes.includes(e.c)) && !x.del)
            o.push({
                id: e.id, d: x.d || e.d, k: e.id, c: e.c, t: e.t, time: x.time || e.time, room: x.room !== undefined ? x.room : e.room
            });
    });
    return o.sort((a, b) => a.d - b.d || a.time.localeCompare(b.time));
};
