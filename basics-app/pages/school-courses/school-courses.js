// ======================================================================
// school-courses.js  (universities)
// The course catalogue (code, units, level, semester, lecturer), the
// departments in each faculty, and course registrations waiting for an
// adviser, HoD or Dean to approve. Each catalogue course has a teaching
// space (lessons, tests) once a lecturer is assigned; its tests can fill CA.
// ======================================================================

pages.scourse = () => {
    const tabs = [['courses', 'Courses'], ['depts', 'Departments']];
    if (can('courses', 'approve')) tabs.push(['queue', 'Registration']);
    const tab = TAB.uc || 'courses';
    const add = can('courses', 'edit') ? (tab === 'depts' ? `<button class='btn p' data-udnew>${icon('plus', 16)} New department</button>`
        : tab === 'courses' ? `<button class='btn p' data-ucnew>${icon('plus', 16)} New course</button>` : `<button class='btn' data-uregfor>Register a student</button>`) : '';
    const head = pageHeader('Course catalogue', tab === 'queue' ? 'Registrations waiting for approval. Carryovers come first; a student over the unit limit needs their HoD.'
        : tab === 'depts' ? 'Faculties and departments. Each department keeps its own course list.'
            : 'Each department’s course list by level and semester. It is kept from session to session, so when students move up a level they get that level’s list. HoDs edit their own department’s list.', add) + tabsBar('uc', tabs, tab);
    const depts = load('udepts', '/api/school/uni/departments', 'scourse');
    if (!depts) return head + loading('', '');
    if (depts.error) return head + empty(depts.error);
    if (tab === 'depts') return head + deptsView(depts);
    if (tab === 'queue') return head + queueView();
    if (!depts.length) return head + `<div class='card'>${empty('Add your faculties and departments first, then the courses each department offers.')}<div class='sform-foot'><button class='btn p' data-stab='uc:depts'>Go to departments</button></div></div>`;
    return head + coursesView(depts);
};

function deptsView(depts) {
    if (!depts.length) return `<div class='card'>${empty('No departments yet. Add one for each department, with the faculty it belongs to.')}</div>`;
    const byFac = {};
    depts.forEach(d => (byFac[d.faculty] = byFac[d.faculty] || []).push(d));
    return Object.entries(byFac).map(([f, list]) => `<h3 class='shub-h'>${E(f)}</h3><div class='udepts'>${list.map(d => `<button class='card udept' ${can('courses', 'edit') ? `data-udopen='${d.id}'` : ''}><span class='udept-c'>${E(d.code || d.name.slice(0, 3).toUpperCase())}</span><b>${E(d.name)}</b><span class='sub'>${E(d.programme || '')}${d.programme ? ' · ' : ''}${d.duration_years} years</span><span class='sub'>${plural(d.students, 'student')} · ${plural(d.courses, 'course')}</span></button>`).join('')}</div>`).join('');
}

function coursesView(depts) {
    const f = TAB.ucf || {};
    const list = load('ucourses', '/api/school/uni/courses', 'scourse');
    const bar = `<div class='sbar'><div class='row' style='gap:8px;flex-wrap:wrap'>
<select class='ssearch' data-ucf='department' aria-label='Department'><option value=''>All departments</option>${depts.map(d => `<option${f.department === d.name ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select>
<select class='ssearch' data-ucf='level' aria-label='Level'><option value=''>All levels</option>${['100', '200', '300', '400', '500', '600'].map(l => `<option value='${l}'${f.level === l ? ' selected' : ''}>${l}L</option>`).join('')}</select>
<select class='ssearch' data-ucf='semester' aria-label='Semester'><option value=''>Both semesters</option>${['First', 'Second'].map(s => `<option${f.semester === s ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
<input class='ssearch' type='search' placeholder='Search code or title' value='${E(f.q || '')}' data-ucq aria-label='Search courses'></div>`;
    if (!list) return bar + loading('', '');
    if (list.error) return bar + empty(list.error);
    const q = (f.q || '').toLowerCase();
    const shown = list.filter(c => (!f.department || c.department === f.department) && (!f.level || c.level === f.level)
        && (!f.semester || c.semester === f.semester || c.semester === 'Both') && (!q || (c.code + ' ' + c.title).toLowerCase().includes(q)));
    const units = shown.reduce((n, c) => n + c.units, 0);
    return bar + `<div class='card stable'>${shown.length ? `<table class='tb ucat'><thead><tr><th>Code</th><th>Course</th><th class='nr'>Units</th><th>Lecturer</th><th class='nr'>Registered</th><th>Results</th><th></th></tr></thead><tbody>${shown.map(c => `<tr class='${can('courses', 'edit') ? 'uclick' : ''}' ${can('courses', 'edit') ? `data-ucopen='${c.id}' tabindex='0'` : ''}><td><b>${E(c.code)}</b>${c.kind !== 'Core' ? `<div class='sub'>${E(c.kind)}</div>` : ''}</td><td>${E(c.title)}<div class='sub'>${E(c.department)}${c.level ? ' · ' + E(c.level) + 'L' : ''} · ${E(c.semester)} semester</div></td><td class='nr'>${c.units}</td><td>${c.lecturer ? E(c.lecturer) : `<span class='sub'>Not assigned</span>`}${c.lecturer_id === ME.id ? ' ' + pill('You', 'n') : ''}</td><td class='nr'>${c.registered}</td><td>${pill(c.stage_label, c.stage === 'senate' ? 'ok' : c.stage === 'draft' ? 'n' : 'wait')}</td><td class='ar'>${c.space_id && c.lecturer_id === ME.id ? `<button class='btn sm' data-ucspacego='${c.space_id}' title='Lessons, tests and assignments for this course'>Open space</button>` : ''}</td></tr>`).join('')}</tbody></table><p class='sub' style='margin:10px 4px 0'>${plural(shown.length, 'course')} · ${units} units</p>` : empty('No courses match.')}</div>`;
}

function queueView() {
    const qd = load('uqueue', '/api/school/uni/registration/queue', 'scourse');
    if (!qd) return loading('', '');
    if (qd.error) return empty(qd.error);
    if (!qd.length) return `<div class='card'>${empty('No registrations are waiting for you.')}</div>`;
    return `<div class='uqueue'>${qd.map(s => `<div class='card uq'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${E(s.name)}</b><div class='sub'>${E(s.matric)} · ${E(s.department)} ${s.level ? E(s.level) + 'L' : ''}</div></div><span class='sub'><b>${s.units}</b> of ${s.max_units} units · ${s.pending} waiting ${s.over ? pill('Over the limit: HoD decides', 'bad') : ''}</span></div>
<div class='uq-c'>${s.courses.map(c => `<span class='sp ${c.carryover ? 'sp-bad' : c.status === 'approved' ? 'sp-ok' : ''}'>${E(c.code)} · ${c.units}${c.carryover ? ' · carryover' : ''}</span>`).join('')}</div>
<div class='sform-foot'><button class='btn p sm' data-uqd='${s.id}:approved'>Approve</button><button class='btn sm' data-uqd='${s.id}:rejected'>Send back</button><button class='btn sm' data-uqopen='${s.id}'>Change courses</button></div></div>`).join('')}</div>`;
}

function uniCourseForm(c) {
    const dir = SC.dir || {}, depts = SC.udepts || [];
    const lecturers = (dir.staff || []);
    return `<h2>${c ? E(c.code) : 'New course'}</h2><form class='sform' data-ucsave='${c ? c.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'code', label: 'Code (e.g. CSC 201)', required: true }, c ? c.code : '')}${fieldHtml({ key: 'title', label: 'Title', required: true }, c ? c.title : '')}
${fieldHtml({ key: 'units', label: 'Credit units', type: 'number', required: true }, c ? c.units : 3)}
<label class='fl'>Department<select name='department' required><option value=''>Choose…</option>${depts.map(d => `<option${c && c.department === d.name ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select></label>
${fieldHtml({ key: 'level', label: 'Level', type: 'select', options: ['100', '200', '300', '400', '500', '600', '700', '800'], required: true }, c ? c.level : '100')}
${fieldHtml({ key: 'semester', label: 'Semester', type: 'select', options: ['First', 'Second', 'Both'], required: true }, c ? c.semester : 'First')}
${fieldHtml({ key: 'kind', label: 'Type', type: 'select', options: ['Core', 'Required', 'Elective'], required: true }, c ? c.kind : 'Core')}
<label class='fl'><span class='fl-l'>Lecturer <span class='opt'>optional</span></span><select name='lecturer_id'><option value=''>Not assigned</option>${lecturers.map(s => `<option value='${s.id}'${c && c.lecturer_id === s.id ? ' selected' : ''}>${E(s.name)}</option>`).join('')}</select></label></div>
<p class='sub'>The lecturer enters this course's scores and takes its attendance. Core courses are for the department's students at that level. Required courses (such as GST) are offered to every student at that level, whatever their department. Both are ticked automatically when a student registers.</p>
<div class='sform-foot'><button class='btn p' type='submit'>${c ? 'Save course' : 'Add course'}</button>${c && can('courses', 'approve') ? `<button class='btn danger' type='button' data-ucdel='${c.id}'>Delete</button>` : ''}</div></form>`;
}

function deptForm(d) {
    const facs = [...new Set((SC.udepts || []).map(x => x.faculty))];
    return `<h2>${d ? E(d.name) : 'New department'}</h2><form class='sform' data-udsave='${d ? d.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'name', label: 'Department', required: true }, d ? d.name : '')}${fieldHtml({ key: 'code', label: 'Code (e.g. CSC)' }, d ? d.code : '')}
<label class='fl'>Faculty or college<input name='faculty' list='ufacs' required value='${E(d ? d.faculty : '')}' placeholder='Faculty of Science'><datalist id='ufacs'>${facs.map(f => `<option value='${E(f)}'>`).join('')}</datalist></label>
${fieldHtml({ key: 'programme', label: 'Degree programme (e.g. B.Sc. Computer Science)' }, d ? d.programme : '')}
${fieldHtml({ key: 'duration_years', label: 'Programme length (years)', type: 'number', required: true }, d ? d.duration_years : 4)}</div>
<p class='sub'>The faculty is what a Dean's role covers; the department is what a Head of Department's role covers.</p>
<div class='sform-foot'><button class='btn p' type='submit'>${d ? 'Save' : 'Add department'}</button>${d && can('courses', 'approve') ? `<button class='btn danger' type='button' data-uddel='${d.id}'>Delete</button>` : ''}</div></form>`;
}

async function openStudentRegistration(id) {
    const d = await attempt(() => api.get('/api/school/uni/registration?student_id=' + id));
    if (d) openModal(registrationHtml(d, true), true);
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-ucnew]') || (x = t.closest('[data-ucopen]'))) {
        await needDir();
        openModal(uniCourseForm(x ? (SC.ucourses || []).find(c => c.id === x.dataset.ucopen) : null), true);
        return;
    }
    if (t.closest('[data-udnew]') || (x = t.closest('[data-udopen]'))) {
        openModal(deptForm(x ? (SC.udepts || []).find(d => d.id === x.dataset.udopen) : null));
        return;
    }
    if (x = t.closest('[data-ucdel]')) {
        if (confirm('Delete this course from the catalogue?') && await attempt(() => api.del('/api/school/uni/courses/' + x.dataset.ucdel), { success: 'Course deleted' })) {
            closeModal(); drop('ucourses'); redrawSchool('scourse');
        }
        return;
    }
    if (x = t.closest('[data-uddel]')) {
        if (confirm('Delete this department?') && await attempt(() => api.del('/api/school/uni/departments/' + x.dataset.uddel), { success: 'Department deleted' })) {
            closeModal(); drop('udepts', 'dir'); redrawSchool('scourse');
        }
        return;
    }
    if (x = t.closest('[data-uqd]')) {
        const [id, decision] = x.dataset.uqd.split(':');
        let note = '';
        if (decision === 'rejected') {
            note = (prompt('What should the student change? They will see this.') || '').trim();
            if (!note) return;
        }
        if (await attempt(() => api.post(`/api/school/uni/registration/${id}/decide`, { decision, note }), { success: decision === 'approved' ? 'Approved. The student has been told.' : 'Sent back to the student' })) {
            drop('uqueue', 'ucourses', 'overview'); redrawSchool('scourse');
        }
        return;
    }
    if (x = t.closest('[data-uqopen]')) return openStudentRegistration(x.dataset.uqopen);
    if (t.closest('[data-uregfor]')) {
        await needDir();
        openModal(`<h2>Register a student</h2><p class='sub'>Choose the student, then tick their courses. Registrations you save are approved at once.</p><input class='ssearch' type='search' placeholder='Search students' data-kfilter-list aria-label='Search students' style='margin:10px 0;width:100%'><div class='kpick'>${(SC.dir.students || []).map(s => `<button class='kp ulink' data-uqopen='${s.id}'><span>${E(s.name)}</span><span class='sub'>${E(s.class_name || '')}</span></button>`).join('')}</div>`, true);
    }
});

document.addEventListener('change', e => {
    const x = e.target.closest('[data-ucf]');
    if (!x) return;
    TAB.ucf = { ...(TAB.ucf || {}), [x.dataset.ucf]: x.value };
    redrawSchool('scourse');
});

document.addEventListener('input', e => {
    if (e.target.matches('[data-ucq]')) {
        TAB.ucf = { ...(TAB.ucf || {}), q: e.target.value };
        clearTimeout(e.target._t);
        e.target._t = setTimeout(() => { redrawSchool('scourse'); const s = $('[data-ucq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
    } else if (e.target.matches('[data-kfilter-list]')) {
        const q = e.target.value.toLowerCase();
        e.target.parentNode.querySelectorAll('.kp').forEach(l => { l.hidden = q && !l.textContent.toLowerCase().includes(q); });
    }
});

document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.matches('tr[data-ucopen]')) e.target.click();
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-ucsave]')) {
        e.preventDefault();
        const id = f.dataset.ucsave, v = formValues(f);
        if (await attempt(() => id ? api.put('/api/school/uni/courses/' + id, v) : api.post('/api/school/uni/courses', v), { success: 'Course saved' })) {
            closeModal(); drop('ucourses', 'udepts', 'dir'); redrawSchool('scourse');
        }
    } else if (f = e.target.closest('[data-udsave]')) {
        e.preventDefault();
        const id = f.dataset.udsave, v = formValues(f);
        if (await attempt(() => id ? api.put('/api/school/uni/departments/' + id, v) : api.post('/api/school/uni/departments', v), { success: 'Department saved' })) {
            closeModal(); drop('udepts', 'ucourses', 'dir', 'classes'); redrawSchool('scourse');
        }
    }
});

document.addEventListener('click', e => {
    const x = e.target.closest('[data-ucspacego]');
    if (!x) return;
    e.stopPropagation();
    // The teaching space is an ordinary course: open its lessons as from the Lectures page.
    openCourseId = x.dataset.ucspacego;
    editingNote = null;
    showPage('content');
}, true);
