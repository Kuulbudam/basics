// ======================================================================
// school-students.js
// Students with their class and parents, classes (with form teacher and
// members), the school's terms, and parent accounts linked to children.
// ======================================================================

pages.sstud = () => {
    const tab = TAB.stud || 'students';
    const editing = can('students', 'edit');
    const uni = UNI();
    const head = pageHeader('Students', uni ? 'Students by department and level, their sponsors, and the sessions and semesters.' : 'Students, their classes and parents, and the school terms.',
        editing ? (tab === 'classes' ? `<button class='btn p' data-knew>${icon('plus', 16)} New ${W('class')}</button>` : tab === 'terms' ? `<button class='btn p' data-tnew>${icon('plus', 16)} New ${W('term')}</button>`
            : `${uni && can('students', 'approve') ? `<button class='btn' data-upromote>Promote to next level</button> ` : ''}<button class='btn p' data-pnew>${icon('plus', 16)} Add ${W('parent')}</button>`) : '')
        + tabsBar('stud', [['students', 'Students'], ['classes', uni ? 'Level groups' : 'Classes'], ['terms', uni ? 'Semesters' : 'Terms']], tab);
    if (tab === 'classes') {
        const k = load('classes', '/api/school/classes', 'sstud');
        if (!k) return head + loading('', '');
        return head + (k.length ? `<div class='skls'>${k.map(c => `<button class='card skl' data-kopen='${c.id}'><b>${E(c.name)}</b><span class='sub'>${E(c.section || 'No section')}</span><span class='skl-n'>${c.size}<span class='sub'> students</span></span><span class='sub'>${c.form_teacher ? (uni ? 'Level adviser: ' : 'Form teacher: ') + E(c.form_teacher) : uni ? 'No level adviser yet' : 'No form teacher yet'}</span></button>`).join('')}</div>`
            : `<div class='card'>${empty(uni ? 'Level groups such as CSC 200L are created when you give students a department and level.' : 'No classes yet. Create classes such as JSS 1A, then add students to them.')}</div>`);
    }
    if (tab === 'terms') {
        const t = load('terms', '/api/school/terms', 'sstud');
        if (!t) return head + loading('', '');
        return head + `<div class='card stable'>${t.length ? `<table class='tb'><thead><tr><th>Session</th><th>${W('Term')}</th><th>Starts</th><th>Ends</th><th></th></tr></thead><tbody>${t.map(x => `<tr><td>${E(x.session)}</td><td>${E(x.name)} ${x.current ? pill('Current', 'ok') : ''}</td><td>${x.starts_on ? fmtDay(x.starts_on) : ''}</td><td>${x.ends_on ? fmtDay(x.ends_on) : ''}</td><td class='ar'>${editing ? `<button class='btn sm' data-topen='${x.id}'>Edit</button>` : ''}</td></tr>`).join('')}</tbody></table>` : empty(`No ${W('terms')} yet. Add the current ${W('term')} so fees, attendance and results know which ${W('term')} they belong to.`)}</div>`;
    }
    const s = load('students', '/api/school/students', 'sstud');
    if (!s) return head + loading('', '');
    if (s.error) return head + empty(s.error);
    const q = (TAB.studq || '').toLowerCase();
    const shown = s.filter(x => !q || (x.name + ' ' + x.matric + ' ' + x.class_name + ' ' + x.department + ' ' + x.parents.map(p => p.name).join(' ')).toLowerCase().includes(q));
    if (uni) return head + uniStudents(s, shown, editing);
    return head + `<div class='sbar'><span class='sub'>${s.length} students · ${s.filter(x => !x.class_name).length} without a class</span><input class='ssearch' type='search' placeholder='Search students' value='${E(TAB.studq || '')}' data-studq aria-label='Search students'></div>
<div class='card stable'>${shown.length ? `<table class='tb'><thead><tr><th>Student</th><th>Admission no.</th><th>Class</th><th>Parents</th></tr></thead><tbody>${shown.map(x => `<tr><td><b>${E(x.name)}</b><div class='sub'>${E(x.email)}</div></td><td>${E(x.matric)}</td><td>${x.class_name ? E(x.class_name) : `<span class='sub'>None</span>`}</td><td>${x.parents.map(p => `<div>${E(p.name)} <span class='sub'>${E(p.relation)}${p.phone ? ' · ' + E(p.phone) : ''}</span>${editing ? ` <button class='slink' data-punlink='${p.id}:${x.id}' aria-label='Unlink ${E(p.name)}'>Unlink</button>` : ''}</div>`).join('') || `<span class='sub'>None linked</span>`}</td></tr>`).join('')}</tbody></table>` : empty('No students match.')}</div>`;
};

function uniStudents(s, shown, editing) {
    const st = x => x.academic_status === 'Active' ? '' : ' ' + pill(x.academic_status, x.academic_status === 'Probation' ? 'bad' : x.academic_status === 'Graduated' ? 'ok' : 'wait');
    return `<div class='sbar'><span class='sub'>${plural(s.length, 'student')} · ${s.filter(x => !x.department).length} without a department</span><input class='ssearch' type='search' placeholder='Search name, matric no., department' value='${E(TAB.studq || '')}' data-studq aria-label='Search students'></div>
<div class='card stable'>${shown.length ? `<table class='tb'><thead><tr><th>Student</th><th>Matric no.</th><th>Department</th><th>Level</th><th>Sponsors</th><th></th></tr></thead><tbody>${shown.map(x => `<tr><td><b>${E(x.name)}</b>${st(x)}<div class='sub'>${E(x.email)}</div></td><td>${E(x.matric) || `<span class='sub'>None</span>`}</td><td>${x.department ? E(x.department) + `<div class='sub'>${E(x.faculty)}</div>` : `<span class='sub'>Not set</span>`}</td><td>${x.level ? E(x.level) + 'L' : ''}</td><td>${x.parents.map(p => `<div>${E(p.name)} <span class='sub'>${E(p.relation)}</span>${editing ? ` <button class='slink' data-punlink='${p.id}:${x.id}' aria-label='Unlink ${E(p.name)}'>Unlink</button>` : ''}</div>`).join('') || `<span class='sub'>None</span>`}</td><td class='ar'><span class='row' style='gap:6px;justify-content:flex-end'>${can('results') ? `<button class='btn sm' data-utrans='${x.id}'>Results</button>` : ''}${editing ? `<button class='btn sm' data-uprof='${x.id}'>Edit</button>` : ''}</span></td></tr>`).join('')}</tbody></table>` : empty('No students match.')}</div>`;
}

function profileForm(x) {
    const dir = SC.dir || {};
    return `<h2>${E(x.name)}</h2><p class='sub'>${E(x.email)}. Changing the department or level moves the student into that level group.</p><form class='sform' data-uprofsave='${x.id}'><div class='sgrid'>
${fieldHtml({ key: 'matric', label: 'Matric number' }, x.matric)}
<label class='fl'>Department<select name='department'><option value=''>Choose…</option>${(dir.departments || []).map(d => `<option${d.name === x.department ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select></label>
${fieldHtml({ key: 'level', label: 'Level', type: 'select', options: ['100', '200', '300', '400', '500', '600', '700', '800'] }, x.level)}
${fieldHtml({ key: 'programme', label: 'Programme (if different from the department’s)' }, x.programme)}
${fieldHtml({ key: 'entry_mode', label: 'Mode of entry', type: 'select', options: ['UTME', 'Direct Entry', 'Transfer', 'Pre-degree', 'Postgraduate'] }, x.entry_mode)}
${fieldHtml({ key: 'entry_session', label: 'Year of entry (session)' }, x.entry_session)}
${fieldHtml({ key: 'academic_status', label: 'Academic status', type: 'select', options: ['Active', 'Probation', 'Suspended studies', 'Deferred', 'Withdrawn', 'Rusticated', 'Graduated'], required: true }, x.academic_status)}
<label class='fl'>Level adviser <span class='opt'>optional</span><select name='adviser_id'><option value=''>None</option>${(dir.staff || []).map(s => `<option value='${s.id}'${s.id === x.adviser_id ? ' selected' : ''}>${E(s.name)}</option>`).join('')}</select></label></div>
<div class='sform-foot'><button class='btn p' type='submit'>Save</button></div></form>`;
}

function classForm(k) {
    if (UNI()) return groupForm(k);
    const dir = SC.dir || {}, members = new Set(k ? k.students : []);
    return `<h2>${k ? E(k.name) : 'New class'}</h2><form class='sform' data-ksave='${k ? k.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'name', label: 'Class name', required: true }, k ? k.name : '')}${fieldHtml({ key: 'section', label: 'Section (e.g. Junior, Senior, Primary)' }, k ? k.section : '')}
${fieldHtml({ key: 'form_teacher_id', label: 'Form teacher', type: 'staff' }, k ? k.form_teacher_id : '', dir)}</div>
<h3 class='sfh'>Students</h3><p class='sub'>A student belongs to one class; ticking moves them here.</p><input class='ssearch' type='search' placeholder='Filter' data-kfilter aria-label='Filter students' style='margin:8px 0'>
<div class='kpick'>${(dir.students || []).map(s => `<label class='kp'><input type='checkbox' name='st-${s.id}' ${members.has(s.id) ? 'checked' : ''}><span>${E(s.name)}</span><span class='sub'>${E(s.class_name || '')}</span></label>`).join('') || empty('No students in the school yet.')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>${k ? 'Save class' : 'Create class'}</button>${k && can('students', 'approve') ? `<button class='btn danger' type='button' data-kdel='${k.id}'>Delete class</button>` : ''}</div></form>`;
}

function groupForm(k) {
    const dir = SC.dir || {};
    return `<h2>${k ? E(k.name) : 'New level group'}</h2><p class='sub'>Students are placed in their group automatically from their department and level. Create one here to name it or give it a level adviser before students arrive.</p><form class='sform' data-ksave='${k ? k.id : ''}'><div class='sgrid'>
<label class='fl'>Department<select name='department' required><option value=''>Choose…</option>${(dir.departments || []).map(d => `<option${k && d.name === k.department ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select></label>
${fieldHtml({ key: 'level', label: 'Level', type: 'select', options: ['100', '200', '300', '400', '500', '600', '700', '800'], required: true }, k ? k.level : '100')}
${fieldHtml({ key: 'name', label: 'Name (leave empty for e.g. CSC 200L)' }, k ? k.name : '')}${fieldHtml({ key: 'form_teacher_id', label: 'Level adviser', type: 'staff' }, k ? k.form_teacher_id : '', dir)}</div>
<div class='sform-foot'><button class='btn p' type='submit'>Save</button>${k && can('students', 'approve') && !k.size ? `<button class='btn danger' type='button' data-kdel='${k.id}'>Delete</button>` : ''}</div></form>`;
}

function termForm(t) {
    if (UNI()) return `<h2>${t ? 'Edit semester' : 'New semester'}</h2><form class='sform' data-tsave='${t ? t.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'session', label: 'Session (e.g. 2026/2027)', required: true }, t ? t.session : '')}${fieldHtml({ key: 'name', label: 'Semester', type: 'select', options: ['First Semester', 'Second Semester'], required: true }, t ? t.name : '')}
${fieldHtml({ key: 'starts_on', label: 'Starts', type: 'date' }, t ? t.starts_on : '')}${fieldHtml({ key: 'ends_on', label: 'Ends', type: 'date' }, t ? t.ends_on : '')}</div>
<label class='kp' style='margin:6px 0 4px'><input type='checkbox' name='current' ${!t || t.current ? 'checked' : ''}><span>This is the current semester</span></label>
<p class='sub'>Course registration, results and lecture attendance all belong to the current semester.</p>
<div class='sform-foot'><button class='btn p' type='submit'>Save semester</button></div></form>`;
    return `<h2>${t ? 'Edit term' : 'New term'}</h2><form class='sform' data-tsave='${t ? t.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'session', label: 'Session (e.g. 2026/2027)', required: true }, t ? t.session : '')}${fieldHtml({ key: 'name', label: 'Term', type: 'select', options: ['First term', 'Second term', 'Third term'], required: true }, t ? t.name : '')}
${fieldHtml({ key: 'starts_on', label: 'Starts', type: 'date' }, t ? t.starts_on : '')}${fieldHtml({ key: 'ends_on', label: 'Ends', type: 'date' }, t ? t.ends_on : '')}</div>
<label class='kp' style='margin:6px 0 4px'><input type='checkbox' name='current' ${!t || t.current ? 'checked' : ''}><span>This is the current term</span></label>
<div class='sform-foot'><button class='btn p' type='submit'>Save term</button></div></form>`;
}

function parentForm() {
    const dir = SC.dir || {};
    return `<h2>Add a ${W('parent')}</h2><p class='sub'>${UNI() ? 'Sponsors sign in to pay fees and follow results and CGPA. If the email already has a sponsor account, the student is added to it.' : 'Parents sign in to pay fees, see attendance and read report cards. If the email already has a parent account, the child is added to it.'}</p>
<form class='sform' data-psave><div class='sgrid'>${fieldHtml({ key: 'name', label: 'Full name', required: true })}${fieldHtml({ key: 'email', label: 'Email', required: true })}${fieldHtml({ key: 'phone', label: 'Phone' })}
${fieldHtml({ key: 'relation', label: 'Relation', type: 'select', options: ['Mother', 'Father', 'Guardian', 'Sponsor'] }, 'Mother')}</div>
<h3 class='sfh'>Children</h3><input class='ssearch' type='search' placeholder='Filter' data-kfilter aria-label='Filter students' style='margin:8px 0'><div class='kpick'>${(dir.students || []).map(s => `<label class='kp'><input type='checkbox' name='ch-${s.id}'><span>${E(s.name)}</span><span class='sub'>${E(s.class_name || '')}</span></label>`).join('')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>Create ${W('parent')} account</button></div></form>`;
}

const needDir = async () => { if (!SC.dir) SC.dir = await attempt(() => api.get('/api/school/directory')) || {}; };

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-knew]') || (x = t.closest('[data-kopen]'))) {
        await needDir();
        openModal(classForm(x ? (SC.classes || []).find(k => k.id === x.dataset.kopen) : null), true);
        return;
    }
    if (t.closest('[data-tnew]') || (x = t.closest('[data-topen]'))) {
        openModal(termForm(x ? (SC.terms || []).find(k => k.id === x.dataset.topen) : null));
        return;
    }
    if (x = t.closest('[data-uprof]')) {
        await needDir();
        openModal(profileForm((SC.students || []).find(s => s.id === x.dataset.uprof)), true);
        return;
    }
    if (t.closest('[data-upromote]')) {
        const p = await attempt(() => api.post('/api/school/students/promote', {}));
        if (!p) return;
        const msg = `${plural(p.moved, 'student')} will move up one level.` + (p.final_year.length ? ` ${plural(p.final_year.length, 'final-year student')} stay where they are: ${p.final_year.slice(0, 5).join(', ')}${p.final_year.length > 5 ? '…' : ''}.` : '') + (p.skipped ? ` ${p.skipped} without a department, level or active status are left alone.` : '') + ' Do this once, at the start of a new session.';
        if (!confirm(msg)) return;
        if (await attempt(() => api.post('/api/school/students/promote', { confirm: true }), { success: 'Students promoted' })) {
            drop('students', 'classes', 'dir'); redrawSchool('sstud');
        }
        return;
    }
    if (t.closest('[data-pnew]')) {
        await needDir();
        openModal(parentForm(), true);
        return;
    }
    if (x = t.closest('[data-kdel]')) {
        if (confirm('Delete this class? Its students will have no class.') && await attempt(() => api.del('/api/school/classes/' + x.dataset.kdel), { success: 'Class deleted' })) {
            closeModal(); drop('classes', 'dir', 'students'); redrawSchool('sstud');
        }
        return;
    }
    if (x = t.closest('[data-punlink]')) {
        const [p, s] = x.dataset.punlink.split(':');
        if (confirm('Unlink this parent from the student?') && await attempt(() => api.del(`/api/school/parents/${p}/children/${s}`), { success: 'Unlinked' })) {
            drop('students'); redrawSchool('sstud');
        }
    }
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-ksave]')) {
        e.preventDefault();
        const v = formValues(f), id = f.dataset.ksave;
        const body = UNI() ? { name: v.name, department: v.department, level: v.level, form_teacher_id: v.form_teacher_id }
            : { name: v.name, section: v.section, form_teacher_id: v.form_teacher_id, students: (SC.dir.students || []).filter(s => v['st-' + s.id]).map(s => s.id) };
        if (await attempt(() => id ? api.put('/api/school/classes/' + id, body) : api.post('/api/school/classes', body), { success: 'Class saved' })) {
            closeModal(); drop('classes', 'dir', 'students'); redrawSchool('sstud');
        }
    } else if (f = e.target.closest('[data-tsave]')) {
        e.preventDefault();
        const v = formValues(f), id = f.dataset.tsave;
        if (await attempt(() => id ? api.put('/api/school/terms/' + id, v) : api.post('/api/school/terms', v), { success: W('Term') + ' saved' })) {
            closeModal(); drop('terms', 'overview'); redrawSchool('sstud');
        }
    } else if (f = e.target.closest('[data-uprofsave]')) {
        e.preventDefault();
        if (await attempt(() => api.put(`/api/school/students/${f.dataset.uprofsave}/profile`, formValues(f)), { success: 'Saved' })) {
            closeModal(); drop('students', 'classes', 'dir'); redrawSchool('sstud');
        }
    } else if (f = e.target.closest('[data-psave]')) {
        e.preventDefault();
        const v = formValues(f);
        const body = { name: v.name, email: v.email, phone: v.phone, relation: v.relation, children: (SC.dir.students || []).filter(s => v['ch-' + s.id]).map(s => s.id) };
        const r = await attempt(() => api.post('/api/school/parents', body));
        if (r) {
            closeModal();
            if (r.created) shownPassword(r, v.name); else toast('Child added to their existing parent account');
            drop('students'); redrawSchool('sstud');
        }
    }
});

document.addEventListener('input', e => {
    if (e.target.matches('[data-kfilter]')) {
        const q = e.target.value.toLowerCase();
        e.target.closest('form').querySelectorAll('.kp').forEach(l => { l.hidden = q && !l.textContent.toLowerCase().includes(q); });
    } else if (e.target.matches('[data-studq]')) {
        TAB.studq = e.target.value;
        clearTimeout(e.target._t);
        e.target._t = setTimeout(() => { redrawSchool('sstud'); const s = $('[data-studq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
    }
});
