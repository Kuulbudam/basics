// ======================================================================
// course-form.js
// Add / edit a course and its weekly class times.
// ======================================================================

let courseForm = null;

let editingCourseIndex = -1;

const courseFormField = (l, k) => `<label class='fl'>${l}<input data-ff='${k}' value='${E(courseForm[k])}'></label>`;

pages.acform = () => pageHeader(editingCourseIndex < 0 ? 'Add new course' : 'Edit course', 'Set the details and when the class meets each week.', `<button class='btn' data-v='acourse'>Cancel</button>`) + `<div class='two'><div class='card'><div class='row'>${courseFormField('Course code', 'c')}${courseFormField('Title', 't')}</div><div class='row'><label class='fl'>Instructor<select class='ci' data-ff='iid'><option value=''>Unassigned</option>${INSTRUCTORS.map(i => `<option value='${E(i.id)}'${courseForm.iid === i.id ? ' selected' : ''}>${E(i.name)}</option>`).join('')}</select></label>${courseFormField('Lessons planned', 'n')}</div></div><div class='card'><b>Weekly class times</b>${courseForm.s.map((s, j) => `<div class='row' style='flex-wrap:nowrap;margin-top:8px'><select class='ci' data-sd='${j}' aria-label='Day'>${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => `<option${d === s[0] ? ' selected' : ''}>${d}</option>`).join('')}</select><input class='ci' type='time' data-st='${j}' value='${E(s[1])}' aria-label='Time'><input class='ci' data-sr='${j}' value='${E(s[2])}' placeholder='Room' aria-label='Room'><button class='btn' data-rs='${j}' aria-label='Remove time'>✕</button></div>`).join('')}<div class='row' style='justify-content:space-between;margin-top:12px'><button class='btn' data-as2>+ Add class time</button><button class='cta' data-sv>Save course</button></div></div></div>`;

document.addEventListener('input', e => {
    const t = e.target, d = t.dataset;
    if (currentPage !== 'acform')
        return;
    if (d.ff)
        courseForm[d.ff] = t.value;
    else if (d.st !== undefined)
        courseForm.s[+d.st][1] = t.value;
    else if (d.sr !== undefined)
        courseForm.s[+d.sr][2] = t.value;
});

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (currentPage !== 'acform')
        return;
    if (d.sd !== undefined)
        courseForm.s[+d.sd][0] = t.value;
    if (d.ff === 'iid')
        courseForm.iid = t.value;
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'acform')
        return;
    if (t.closest('[data-as2]')) {
        courseForm.s.push(['Mon', '09:00', '']);
        rerenderPage('acform', 'acform');
    }
    if (x = t.closest('[data-rs]')) {
        courseForm.s.splice(+x.dataset.rs, 1);
        rerenderPage('acform', 'acform');
    }
    if (t.closest('[data-sv]')) {
        if (!courseForm.c.trim() || !courseForm.t.trim()) {
            toast('Add a course code and title');
            return;
        }
        const body = {
            code: courseForm.c.trim(), title: courseForm.t.trim(), instructor_id: courseForm.iid || null,
            lessons_total: +courseForm.n || 0, schedule: courseForm.s.filter(s => s[1])
        };
        const editing = editingCourseIndex >= 0 ? SCHOOL_COURSES[editingCourseIndex] : null;
        const saved = await attempt(() => editing ? api.put('/api/courses/' + editing.id, body) : api.post('/api/courses', body), { success: 'Course saved' });
        if (saved) {
            await refreshData({ draw: false });
            showPage('acourse');
        }
    }
});
