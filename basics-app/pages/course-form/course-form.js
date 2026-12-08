// ======================================================================
// course-form.js
// Add / edit a course and its weekly class times.
// ======================================================================

let courseForm = null;

let editingCourseIndex = -1;

// A course is a teaching space: one subject taught by one teacher, where its
// lessons, tests and assignments live. At a secondary school it belongs to a
// class, whose students are enrolled automatically.
const courseFormField = (l, k, extra = '') => `<label class='fl'><span class='fl-l'>${l}</span><input data-ff='${k}' value='${E(courseForm[k])}' ${extra}></label>`;
// Start times every 15 minutes from 6 AM to 9:45 PM (plus a saved time that isn't on the list).
const cfTimes = cur => {
    const out = [];
    for (let m = 6 * 60; m < 22 * 60; m += 15) out.push(`${String(m / 60 | 0).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`);
    if (cur && !out.includes(cur)) out.push(cur), out.sort();
    return out.map(v => { const [h, mm] = v.split(':').map(Number); return [v, `${(h + 11) % 12 + 1}:${String(mm).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`]; });
};
const CF_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

pages.acform = () => {
    const school = SCHOOL && !UNI(), classes = (SC.dir || {}).classes;
    if (school && !classes) load('dir', '/api/school/directory', 'acform');
    const editing = editingCourseIndex >= 0;
    return pageHeader(editing ? 'Edit course' : 'Add a course',
        school ? `A course is one subject taught to one ${W('class')}, for example Mathematics for JSS 1A. The teacher posts lessons, tests and assignments there, and test marks can fill CA on the Results page.`
            : 'A course is where a teacher posts lessons, tests and assignments for one subject.')
        + `<div class='cf'><section class='card'><h3 class='cf-h'>Details</h3><div class='sgrid'>
${courseFormField('Course code', 'c', `placeholder='${school ? 'MTH-JSS1A' : 'MTH 101'}' maxlength='20'`)}${courseFormField('Title', 't', "placeholder='Mathematics'")}
${school ? `<label class='fl'><span class='fl-l'>${W('Class')}</span><select data-ff='k'><option value=''>${classes ? (classes.length ? `Choose a ${W('class')}` : `No ${W('class')}es yet`) : 'Loading…'}</option>${(classes || []).map(k => `<option value='${k.id}'${courseForm.k === k.id ? ' selected' : ''}>${E(k.name)}</option>`).join('')}</select></label>` : ''}
<label class='fl'><span class='fl-l'>Teacher</span><select data-ff='iid'><option value=''>Not assigned yet</option>${INSTRUCTORS.map(i => `<option value='${E(i.id)}'${courseForm.iid === i.id ? ' selected' : ''}>${E(i.name)}</option>`).join('')}</select></label>
${courseFormField('Lessons planned', 'n', "type='number' min='0' max='1000'")}</div>
${school ? `<p class='sub cf-note'>Everyone in the ${W('class')} is enrolled now, and students who join the ${W('class')} later are enrolled too.${classes && !classes.length ? ` Create ${W('class')}es on the Students page first.` : ''}</p>` : `<p class='sub cf-note'>Students join with the course's join code, shown on the Courses page after saving.</p>`}</section>
<section class='card'><h3 class='cf-h'>Weekly class times <span class='opt'>optional</span></h3><p class='sub cf-note'>Shown on the timetable and the students' schedule.</p>
<div class='cf-times'>${courseForm.s.map((s, j) => `<div class='cf-t'><select data-sd='${j}' aria-label='Day'>${CF_DAYS.map(d => `<option${d === s[0] ? ' selected' : ''}>${d}</option>`).join('')}</select><select data-st='${j}' aria-label='Start time'>${cfTimes(s[1]).map(([v, l]) => `<option value='${v}'${v === s[1] ? ' selected' : ''}>${l}</option>`).join('')}</select><input data-sr='${j}' value='${E(s[2])}' placeholder='Room' aria-label='Room'><button class='cf-x' data-rs='${j}' aria-label='Remove this class time'>${icon('x', 16)}</button></div>`).join('') || `<p class='sub'>No class times yet.</p>`}</div>
<button class='btn sm' data-as2>${icon('plus', 14)} Add a class time</button></section></div>
<div class='sform-foot'><button class='btn p' data-sv>${editing ? 'Save changes' : 'Create course'}</button><button class='btn' data-v='acourse'>Cancel</button></div>`;
};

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
    if (d.st !== undefined)
        courseForm.s[+d.st][1] = t.value;
    if (d.ff === 'iid' || d.ff === 'k')
        courseForm[d.ff] = t.value;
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
        if (SCHOOL && !UNI() && !courseForm.k) {
            toast(`Choose the ${W('class')} this course is for`);
            return;
        }
        const body = {
            code: courseForm.c.trim(), title: courseForm.t.trim(), instructor_id: courseForm.iid || null,
            lessons_total: +courseForm.n || 0, schedule: courseForm.s.filter(s => s[1]), class_id: courseForm.k || null
        };
        const editing = editingCourseIndex >= 0 ? SCHOOL_COURSES[editingCourseIndex] : null;
        const saved = await attempt(() => editing ? api.put('/api/courses/' + editing.id, body) : api.post('/api/courses', body), { success: 'Course saved' });
        if (saved) {
            await refreshData({ draw: false });
            showPage('acourse');
        }
    }
});
