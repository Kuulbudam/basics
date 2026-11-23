// ======================================================================
// student-progress.js
// Instructor Student progress page: table of students with filters.
// ======================================================================

const progressFilters = {
    q: '', c: 'All', s: 'All'
};

let progressStudentId = null;

const progressRows = () => USERS.map(u => ({
    u, a: studentAnalytics(u)
})).filter(r => r.u.s === 'Active' && coursesOfStudent(r.u).some(c => TAUGHT_COURSE_CODES.includes(c)) && (progressFilters.c === 'All' || coursesOfStudent(r.u).includes(progressFilters.c)) && (progressFilters.s === 'All' || r.a.st === progressFilters.s) && r.u.n.toLowerCase().includes(progressFilters.q.toLowerCase()));

const progressTable = () => {
    const r = progressRows();
    return `<p class='sub'>Showing ${r.length} students</p>` + (r.length ? table(['Student', 'Level', 'Accuracy', 'Note completion', 'Missed', 'Status', ''], r.map(x => [E(x.u.n), E(x.u.l), `${x.a.acc}%${progressBar(x.a.acc)}`, `${x.a.note}%${progressBar(x.a.note)}`, x.a.m.reduce((s, y) => s + y[1], 0), statusChip(x.a.st), `<button class='btn p' data-pd='${E(x.u.id)}'>View analysis</button>`])) : `<p class='sub'>No students match these filters.</p>`);
};

pages.prog = () => {
    const r = progressRows(), cnt = {};
    r.forEach(x => x.a.m.forEach(y => cnt[y[0]] = (cnt[y[0]] || 0) + y[1]));
    const top = Object.entries(cnt).sort((a, b) => b[1] - a[1]).slice(0, 4);
    return pageHeader('Student progress', 'How each student is doing across your courses.') + `<div class='grid' style='margin-bottom:16px'>${statCard('Students', r.length)}${statCard('Average accuracy', average(r, x => x.a.acc) + '%')}${statCard('At risk', r.filter(x => x.a.st === 'At risk').length)}${statCard('Average note completion', average(r, x => x.a.note) + '%')}</div><div class='row'><div class='card' style='flex:1 1 300px'><b>Accuracy by student</b>${r.length ? barChart(r.map(x => x.a.acc), r.map(x => x.u.n.split(' ')[0].slice(0, 5)), r.findIndex(x => x.a.st === 'At risk')) : `<p class='sub'>No students yet.</p>`}</div><div class='card' style='flex:1 1 280px'><b>Most missed concepts</b>${top.map(c => `<div style='margin-top:10px'>${E(c[0])} <span class='sub'>${c[1]} misses</span>${progressBar(c[1] / top[0][1] * 100)}</div>`).join('') || `<p class='sub'>No missed concepts yet.</p>`}</div></div><div class='card' style='margin-top:14px'><div class='row'><label class='fl'>Search<input data-pf='q' value='${escapeHtml(progressFilters.q)}' placeholder='Student name'></label>${selectField('Course', 'pf', 'c', ['All', ...TAUGHT_COURSE_CODES], progressFilters)}${selectField('Status', 'pf', 's', ['All', 'On track', 'At risk', 'No data yet'], progressFilters)}</div><div id='pl'>${progressTable()}</div></div>`;
};

document.addEventListener('input', e => {
    const t = e.target, d = t.dataset;
    if (d.pf === 'q') {
        progressFilters.q = t.value;
        $('#pl').innerHTML = progressTable();
    }
});

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-pd]')) {
        progressStudentId = x.dataset.pd;
        showPage('pdet');
    }
});

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (t.tagName === 'SELECT') {
        if (d.pf) {
            progressFilters[d.pf] = t.value;
            rerenderPage('prog', 'prog');
        }
    }
});
