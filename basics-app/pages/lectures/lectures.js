// ======================================================================
// lectures.js
// Instructor Lectures page: the courses an instructor teaches and how many
// lessons are published in each.
// ======================================================================

const notesOf = c => NOTES.filter(n => n.course_id === c.id);

pages.lectures = () => {
    const R = SCHOOL_COURSES, published = R.reduce((a, c) => a + notesOf(c).filter(n => n.status === 'published').length, 0), planned = R.reduce((a, c) => a + notesOf(c).length, 0) || 1;   // published out of all written (drafts included)
    const next = upcomingClasses(R.map(c => c.c))[0];
    return heroHeader(E(ME.department || 'Instructor'), 'instructor', 'Lectures', 'Courses you teach. Open one to manage its lessons.', Math.round(published / planned * 100), 'LESSONS PUBLISHED', `${published} of ${planned === 1 && !published ? 0 : planned} written`) + `<div class='stack' style='margin-top:18px'>${R.map(c => {
        const list = notesOf(c), pub = list.filter(n => n.status === 'published').length;
        return `<div class='card' style='padding:14px 18px'><div class='row' style='justify-content:space-between;align-items:center'><span style='display:flex;gap:14px;align-items:center'><span class='sqb'></span><span><span style='font-size:11px;color:var(--cr);font-weight:600'>${E(c.c)}</span><br><b style='text-transform:uppercase'>${E(c.t)}</b><br><span class='sub'>${pub} published · ${list.length - pub} draft · ${c.s.map(s => E(s[0] + ' ' + s[1])).join(', ') || 'No class times'}</span></span></span><button class='btn p' data-oc='${E(c.id)}'>Manage lessons</button></div></div>`;
    }).join('') || `<div class='card'>You are not teaching any courses yet. Ask your administrator to assign you one.</div>`}</div><div class='two' style='margin-top:18px'><div class='card hero' style='padding:28px'><b style='font-size:18px'>Next class</b><p class='sub'>${next ? E(next.c) + ' · ' + formatDate(next.d) + ' ' + E(next.time) : 'No classes scheduled'}</p><button class='btn' data-v='icc'>Open class calendar</button></div><div class='card'><b>Basics for your lessons</b><p class='sub'>Publish a lesson and generate its Basics. Students get every key concept, highlighted in the note.</p></div></div>`;
};

document.addEventListener('click', e => {
    const x = e.target.closest('[data-oc]');
    if (x && currentPage === 'lectures') {
        openCourseId = x.dataset.oc;
        editingNote = null;
        showPage('content');
    }
});
