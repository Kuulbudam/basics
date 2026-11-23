// ======================================================================
// analysis.js
// Admin school-wide analysis with filters.
// ======================================================================

const analysisFilters = {
    g: 'Level', l: 'All', c: 'All', d: 'All'
};

const analysisStudents = () => USERS.filter(u => u.s === 'Active' && (analysisFilters.l === 'All' || u.l === analysisFilters.l) && (analysisFilters.d === 'All' || u.d === analysisFilters.d) && (analysisFilters.c === 'All' || coursesOfStudent(u).includes(analysisFilters.c))).map(u => ({ u, a: studentAnalytics(u) }));

const groupStudents = () => {
    const g = {};
    analysisStudents().forEach(x => {
        (analysisFilters.g === 'Level' ? ['Level ' + x.u.l] : analysisFilters.g === 'Department' ? [x.u.d] : coursesOfStudent(x.u).filter(c => analysisFilters.c === 'All' || c === analysisFilters.c)).forEach(k => (g[k] = g[k] || []).push(x));
    });
    return Object.entries(g).sort();
};

const analysisResults = () => {
    const G = groupStudents(), U = analysisStudents(), cnt = {};
    U.forEach(x => x.a.m.forEach(y => cnt[y[0]] = (cnt[y[0]] || 0) + y[1]));
    const top = Object.entries(cnt).sort((a, b) => b[1] - a[1]).slice(0, 5);
    return `<div class='grid' style='margin:14px 0'>${statCard('Students', U.length)}${statCard('Average accuracy', average(U, x => x.a.acc) + '%')}${statCard('Mastery rate', average(U, x => x.a.mas) + '%')}${statCard('At risk', U.filter(x => x.a.st === 'At risk').length)}</div><div class='row'><div class='card' style='flex:1 1 300px'><b>Average accuracy by ${analysisFilters.g.toLowerCase()}</b>${G.length ? barChart(G.map(g => average(g[1], x => x.a.acc)), G.map(g => g[0].replace('Level ', 'L').slice(0, 5)), 0) : '<p class=sub>No data</p>'}</div><div class='card' style='flex:1 1 280px'><b>Most missed concepts</b>${top.map(c => `<div style='margin-top:10px'>${E(c[0])} <span class='sub'>${c[1]}</span>${progressBar(c[1] / top[0][1] * 100)}</div>`).join('') || '<p class=sub>No missed concepts yet.</p>'}</div></div><div class='card' style='margin-top:14px'><b>By ${analysisFilters.g.toLowerCase()}</b>${table([analysisFilters.g, 'Students', 'Accuracy', 'Mastery', 'Notes', 'At risk'], G.map(g => [E(g[0]), g[1].length, average(g[1], x => x.a.acc) + '%', average(g[1], x => x.a.mas) + '%', average(g[1], x => x.a.note) + '%', g[1].filter(x => x.a.st === 'At risk').length]))}</div><div class='card' style='margin-top:14px'><b>Every student</b>${table(['Student', 'Level', 'Department', 'Accuracy', 'Mastery', 'Notes', 'Top missed', 'Status'], U.map(x => [E(x.u.n), E(x.u.l), E(x.u.d), x.a.acc + '%', x.a.mas + '%', x.a.note + '%', E((x.a.m[0] || ['None'])[0]), statusChip(x.a.st)]))}</div>`;
};

pages.ana = () => pageHeader('Analysis', 'Learning analysis for every student. Group and filter by level, department or course.', `<button class='btn' data-axp>Copy as CSV</button>`) + `<div class='card'><div class='row'>${selectField('Group by', 'af', 'g', ['Level', 'Department', 'Course'], analysisFilters)}${selectField('Level', 'af', 'l', ['All', ...LEVELS], analysisFilters)}${selectField('Department', 'af', 'd', ['All', ...new Set(USERS.map(u => u.d))], analysisFilters)}${selectField('Course', 'af', 'c', ['All', ...SCHOOL_COURSES.map(c => c.c)], analysisFilters)}</div></div><div id='anr'>${analysisResults()}</div>`;

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (t.tagName === 'SELECT') {
        if (d.af) {
            analysisFilters[d.af] = t.value;
            $('#anr').innerHTML = analysisResults();
        }
    }
});

document.addEventListener('click', e => {
    const t = e.target;
    if (t.closest('[data-axp]'))
        copyCsvToClipboard([['name', 'level', 'department', 'accuracy', 'mastery', 'notes', 'top_missed', 'status'], ...analysisStudents().map(x => [x.u.n, x.u.l, x.u.d, x.a.acc, x.a.mas, x.a.note, (x.a.m[0] || ['None'])[0], x.a.st])]);
});
