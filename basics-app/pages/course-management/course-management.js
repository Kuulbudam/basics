// ======================================================================
// course-management.js
// Admin course management: list of courses with Edit and Add.
// ======================================================================

pages.acourse = () => pageHeader('Courses', SCHOOL && !UNI() ? `Each subject taught to a ${W('class')}, with its teacher, class times and lessons. Students in the ${W('class')} are enrolled automatically.` : 'Courses, class times and content across the school.', `<button class='btn p' data-nc>${icon('plus', 16)} Add a course</button>`) + `<div class='two'><div class='card'>${SCHOOL_COURSES.map((c, i) => listRow(E(c.c + ' ' + c.t), `${c.kn ? E(c.kn) + ' · ' : ''}${E(c.l)} · ${plural(c.students, 'student')} · ${notesOf(c).filter(n => n.status === 'published').length} lessons published · ${c.s.map(s => E(s[0] + ' ' + s[1])).join(', ') || 'No class times'}`, 'Join code ' + E(c.join), `<button class='btn' data-ec='${i}'>Edit</button> <button class='btn' data-dc='${i}' aria-label='Delete course'>${icon('trash', 16)}</button>`)).join('') || `<p class='sub'>No courses yet. Add the first one.</p>`}</div><div class='stack'><div class='card'><b>Content health</b>${(STATS.failed_items || []).map(f => `<div class='li'><span>${E(f.title)}: ${f.kind === 'note' ? 'Basics could not be built' : 'script could not be processed'}</span><span class='b'>Review</span></div>`).join('') || `<p class='sub'>Everything was built successfully.</p>`}</div><div class='card hero'><b>${STATS.missed_flagged || 0} missed concepts flagged</b><button class='btn' data-v='ana'>See full analysis</button></div></div></div>`;

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-nc]')) {
        courseForm = {
            c: '', t: '', l: '', iid: '', k: '', n: '20', s: [['Mon', '09:00', '']]
        };
        editingCourseIndex = -1;
        showPage('acform');
    }
    if (x = t.closest('[data-ec]')) {
        editingCourseIndex = +x.dataset.ec;
        const c = SCHOOL_COURSES[editingCourseIndex];
        courseForm = {
            c: c.c, t: c.t, l: c.l, iid: c.iid || '', k: c.k || '', n: String(c.n), s: c.s.map(s => [...s])
        };
        showPage('acform');
    }
    if (x = t.closest('[data-dc]')) {
        const c = SCHOOL_COURSES[+x.dataset.dc];
        if (c && confirm(`Delete ${c.c}? Its lessons, tests and submissions are deleted too.`) && await attempt(() => api.del('/api/courses/' + c.id), { success: 'Course deleted' }))
            await refreshData();
    }
});
