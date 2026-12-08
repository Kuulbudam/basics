// ======================================================================
// course-management.js
// Admin course management: list of courses with Edit and Add.
// ======================================================================

const CM = { q: '', k: '' };
const cmTime = t => { const [h, m] = (t || '').split(':').map(Number); return isNaN(h) ? t : `${(h + 11) % 12 + 1}:${String(m || 0).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };

pages.acourse = () => {
    const school = SCHOOL && !UNI();
    const head = pageHeader('Courses', school ? `Each subject taught to a ${W('class')}, with its teacher, class times and lessons. Students in the ${W('class')} are enrolled automatically.` : 'Courses, class times and content across the school.', `<button class='btn p' data-nc>${icon('plus', 16)} Add a course</button>`);
    const all = SCHOOL_COURSES.map((c, i) => ({ ...c, i }));
    const classes = [...new Set(all.map(c => c.kn).filter(Boolean))].sort();
    const q = CM.q.toLowerCase();
    const shown = all.filter(c => (!CM.k || (CM.k === '-' ? !c.kn : c.kn === CM.k)) && (!q || `${c.c} ${c.t} ${c.l} ${c.kn}`.toLowerCase().includes(q)));
    const failed = STATS.failed_items || [];
    const strip = `<div class='cm-strip'>${failed.length ? `<span class='cm-warn'>${icon('bell', 16)} ${plural(failed.length, 'item')} couldn't be processed: ${failed.slice(0, 2).map(f => E(f.title)).join(', ')}${failed.length > 2 ? '…' : ''}</span>` : `<span class='sub'>${icon('check', 16)} All lessons and scripts processed</span>`}
<span class='sub'>${STATS.missed_flagged || 0} missed concepts flagged</span><button class='slink' data-v='ana'>See analysis</button></div>`;
    if (!all.length) return head + `<div class='card'>${empty(school ? `No courses yet. Add one for each subject a ${W('class')} takes, for example Mathematics for JSS 1A.` : 'No courses yet. Add the first one.')}</div>`;
    const bar = `<div class='sbar cm-bar'><input class='ssearch' type='search' placeholder='Search code, title or teacher' value='${E(CM.q)}' data-cmq aria-label='Search courses'>
${classes.length ? `<select class='ssearch' data-cmk aria-label='${W('Class')}'><option value=''>All ${W('class')}es</option>${classes.map(k => `<option${CM.k === k ? ' selected' : ''}>${E(k)}</option>`).join('')}${all.some(c => !c.kn) ? `<option value='-'${CM.k === '-' ? ' selected' : ''}>No ${W('class')}</option>` : ''}</select>` : ''}
<span class='sub'>${shown.length === all.length ? plural(all.length, 'course') : `${shown.length} of ${all.length}`}</span></div>`;
    const card = c => {
        const lessons = notesOf(c).filter(n => n.status === 'published').length;
        return `<article class='card cm-c'><div class='cm-top'><div><span class='cm-code'>${E(c.c)}</span><h3>${E(c.t)}</h3></div>${c.kn ? pill(c.kn, 'n') : ''}</div>
<div class='cm-meta'><span>${icon('user', 15)} ${c.l && c.l !== 'Unassigned' ? E(c.l) : `<span class='cm-miss'>No teacher yet</span>`}</span><span>${icon('cap', 15)} ${plural(c.students, 'student')}</span><span>${icon('file', 15)} ${plural(lessons, 'lesson')}</span></div>
<div class='cm-times'>${c.s.length ? c.s.map(s => `<span class='cm-time'>${E(s[0])} ${E(cmTime(s[1]))}${s[2] ? ` · ${E(s[2])}` : ''}</span>`).join('') : `<span class='sub'>No class times</span>`}</div>
<div class='cm-foot'>${c.kn ? '' : `<span class='sub'>Join code <b class='cm-join'>${E(c.join)}</b></span>`}<span class='cm-acts'><button class='btn sm' data-ec='${c.i}'>Edit</button><button class='btn sm cm-del' data-dc='${c.i}' aria-label='Delete ${E(c.c)}'>${icon('trash', 15)}</button></span></div></article>`;
    };
    return head + strip + bar + (shown.length ? `<div class='cm-grid'>${shown.map(card).join('')}</div>` : `<div class='card'>${empty('No courses match.')}</div>`);
};

document.addEventListener('input', e => {
    if (e.target.matches('[data-cmq]')) {
        CM.q = e.target.value;
        const at = e.target.selectionStart;
        rerenderPage('acourse', 'acourse');
        const box = document.querySelector('[data-cmq]');
        if (box) { box.focus(); box.setSelectionRange(at, at); }
    }
});
document.addEventListener('change', e => {
    if (e.target.matches('[data-cmk]')) { CM.k = e.target.value; rerenderPage('acourse', 'acourse'); }
});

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
