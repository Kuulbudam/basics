// ======================================================================
// admin-dashboard.js
// Admin dashboard: numbers for the whole school.
// ======================================================================

pages.admin = () => {
    const S = STATS, gaps = S.gaps_by_department || [], top = Math.max(1, ...gaps.map(g => g[1])), people = [...USERS.slice(0, 3).map(u => [u.n, 'Student', u.d, u.s]), ...STAFF.slice(0, 2).map(p => [p.name, p.role === 'admin' ? 'Admin' : 'Instructor', p.department, p.status])];
    return `<h1>${E(SCHOOL ? SCHOOL.name : 'Admin')} dashboard</h1><p class='sub'>Users, courses and Basics health across the school.</p><div class='grid' style='margin:16px 0'>${statCard('Active students', (S.students || 0).toLocaleString())}${statCard('Instructors', S.instructors || 0)}${statCard('Courses', S.courses || 0)}${statCard('Missed concepts flagged', S.missed_flagged || 0)}</div>
<div class='row'><div class='card' style='flex:1 1 300px'><b>Basics generated per day</b>${barChart(S.basics_per_day || [0, 0, 0, 0, 0, 0, 0], WEEK_DAYS, todayIndex())}</div><div class='card' style='flex:1 1 300px'><b>Concept gaps by department</b>${gaps.map(c => `<div style='margin-top:12px'>${E(c[0])} <span class='sub'>${c[1]}</span><div class='mb'><i style='width:${Math.round(c[1] / top * 100)}%'></i></div></div>`).join('') || `<p class='sub'>No gaps recorded yet.</p>`}</div></div>
<div class='row' style='margin-top:14px'><div class='card' style='flex:2 1 420px'><div class='row' style='justify-content:space-between'><b>People</b><button class='btn' data-v='users'>Manage</button></div>${table(['Name', 'Role', 'Department', 'Status'], people.map(p => [E(p[0]), p[1], E(p[2] || ''), statusChip(p[3])]))}</div><div class='card' style='flex:1 1 260px'><b>Flagged for review</b>${(S.failed_items || []).map(f => `<div class='li'><span>${E(f.title)}: ${f.kind === 'note' ? 'Basics could not be built' : 'script could not be processed'}</span><span class='b'>Review</span></div>`).join('') || `<p class='sub'>Nothing flagged.</p>`}</div></div>`;
};
