// ======================================================================
// school-students.js
// Students with their class and parents, classes (with form teacher and
// members) and parent accounts linked to children. termForm() is used by
// the settings page, where sessions and terms/semesters now live.
// ======================================================================

pages.sstud = () => {
    const tab = TAB.stud || 'students';
    const editing = can('students', 'edit');
    const uni = UNI();
    const actions = !editing ? '' : tab === 'classes' ? `<button class='btn p' data-knew>${icon('plus', 16)} New ${W('class')}</button>`
        : `<button class='btn' data-simp>Import CSV</button> <button class='btn' data-sexp>Export</button> <button class='btn' data-pnew>Add ${W('parent')}</button> <button class='btn p' data-stnew>${icon('plus', 16)} Add student</button>`;
    const head = pageHeader('Students', uni ? 'Every student by department and level, with their parents. Open a student to edit them, reset their password or switch their account off.'
        : 'Every student with their class and parents. Open a student to edit them, reset their password or switch their account off.', actions)
        + tabsBar('stud', [['students', 'Students'], ['classes', uni ? 'Level groups' : 'Classes']], tab);
    if (tab === 'classes') {
        const k = load('classes', '/api/school/classes', 'sstud');
        if (!k) return head + loading('', '');
        return head + (uni && can('students', 'approve') ? `<div class='sbar'><span class='sub'>At the start of a new session, move every student up one level.</span><button class='btn' data-upromote>Promote to next level</button></div>` : '')
            + (k.length ? `<div class='skls'>${k.map(c => `<button class='card skl' data-kopen='${c.id}'><b>${E(c.name)}</b><span class='sub'>${E(c.section || (uni ? '' : 'No section'))}</span><span class='skl-n'>${c.size}<span class='sub'> students</span></span><span class='sub'>${c.form_teacher ? (uni ? 'Level adviser: ' : 'Form teacher: ') + E(c.form_teacher) : uni ? 'No level adviser yet' : 'No form teacher yet'}</span></button>`).join('')}</div>`
            : `<div class='card'>${empty(uni ? 'Level groups such as CSC 200L are created when you add students with a department and level.' : 'No classes yet. Create classes such as JSS 1A, then add students to them.')}</div>`);
    }
    const s = load('students', '/api/school/students', 'sstud');
    if (!s) return head + loading('', '');
    if (s.error) return head + empty(s.error);
    const q = (TAB.studq || '').toLowerCase(), g = TAB.studg || '';
    const placeOf = x => uni ? (x.department ? `${x.department} ${x.level ? x.level + 'L' : ''}` : '') : x.class_name;
    const groups = [...new Set(s.map(placeOf).filter(Boolean))].sort();
    const shown = s.filter(x => (!g || (g === '-' ? !placeOf(x) : placeOf(x) === g))
        && (!q || (x.name + ' ' + x.email + ' ' + x.matric + ' ' + placeOf(x) + ' ' + x.parents.map(p => p.name).join(' ')).toLowerCase().includes(q)));
    const unplaced = s.filter(x => !placeOf(x)).length, off = s.filter(x => x.status === 'Disabled').length;
    const status = x => x.status === 'Disabled' ? ' ' + pill('Switched off', 'bad') : uni && x.academic_status && x.academic_status !== 'Active' ? ' ' + pill(x.academic_status, x.academic_status === 'Graduated' ? 'ok' : 'wait') : '';
    return head + `<div class='sbar stud-bar'><input class='ssearch' type='search' placeholder='Search name, email, ${uni ? 'matric no.' : 'admission no.'} or parent' value='${E(TAB.studq || '')}' data-studq aria-label='Search students'>
<select class='ssearch stud-g' data-studg aria-label='${uni ? 'Department and level' : 'Class'}'><option value=''>${uni ? 'All departments and levels' : 'All classes'}</option>${groups.map(x => `<option${g === x ? ' selected' : ''}>${E(x)}</option>`).join('')}${unplaced ? `<option value='-'${g === '-' ? ' selected' : ''}>${uni ? 'No department' : 'No class'} (${unplaced})</option>` : ''}</select>
<span class='sub'>${shown.length === s.length ? plural(s.length, 'student') : `${shown.length} of ${s.length}`}${off ? ` · ${off} switched off` : ''}</span></div>
<div class='card stable'>${shown.length ? `<table class='tb stud-t'><thead><tr><th>Student</th><th>${uni ? 'Matric no.' : 'Admission no.'}</th><th>${uni ? 'Department · level' : W('Class')}</th><th>${W('Parent')}s</th><th></th></tr></thead><tbody>${shown.map(x => `<tr class='sclick${x.status === 'Disabled' ? ' stud-off' : ''}' data-stopen='${x.id}' tabindex='0'><td><b>${E(x.name)}</b>${status(x)}<div class='sub'>${E(x.email)}</div></td><td>${E(x.matric) || `<span class='sub'>None</span>`}</td><td>${placeOf(x) ? E(placeOf(x)) : `<span class='sub'>Not set</span>`}</td><td>${x.parents.length ? x.parents.map(p => E(p.name)).join(', ') : `<span class='sub'>None linked</span>`}</td><td class='ar'>${icon('right', 16)}</td></tr>`).join('')}</tbody></table>`
        : empty(s.length ? 'No students match.' : editing ? 'No students yet. Add them one at a time or import a CSV.' : 'No students yet.')}</div>`;
};

// One student: their details, parents and account actions in one place.
function studentPanel(x) {
    const uni = UNI(), editing = can('students', 'edit');
    const place = uni ? [x.department, x.level && x.level + ' level'].filter(Boolean).join(' · ') : x.class_name;
    return `<div class='stud-h'><div class='sst-av'>${E(initialsOf(x.name))}</div><div><h2>${E(x.name)}</h2><p class='sub'>${E(x.email)}${x.matric ? ' · ' + E(x.matric) : ''}${place ? ' · ' + E(place) : ''}</p></div>${x.status === 'Disabled' ? pill('Switched off', 'bad') : pill('Active', 'ok')}</div>
${editing ? (uni ? profileFormBody(x) : classMoveForm(x)) : ''}
<h3 class='sfh'>${W('Parent')}s</h3><div class='stud-ps'>${x.parents.map(p => `<div class='sline'><span><b>${E(p.name)}</b> <span class='sub'>${E(p.relation)} · ${E(p.email)}${p.phone ? ' · ' + E(p.phone) : ''}</span></span>${editing ? `<button class='slink' data-punlink='${p.id}:${x.id}'>Unlink</button>` : ''}</div>`).join('') || `<p class='sub'>No ${W('parent')} linked yet.${editing ? ` Use “Add ${W('parent')}” on the Students page.` : ''}</p>`}</div>
<div class='sform-foot stud-acts'>${uni && can('results') ? `<button class='btn' data-utrans='${x.id}'>Results</button>` : ''}${editing ? `<button class='btn' data-pwreset='${x.id}' data-who='${E(x.name)}'>Reset password</button><button class='btn ${x.status === 'Disabled' ? '' : 'danger'}' data-ststatus='${x.id}:${x.status === 'Disabled' ? 'Active' : 'Disabled'}'>${x.status === 'Disabled' ? 'Switch account back on' : 'Switch account off'}</button>` : ''}</div>`;
}

function classMoveForm(x) {
    const k = (SC.dir || {}).classes || [];
    return `<form class='sform' data-uprofsave='${x.id}'><div class='sgrid'>${fieldHtml({ key: 'matric', label: 'Admission number' }, x.matric)}
<label class='fl'>${W('Class')}<select name='class_id'><option value=''>No ${W('class')}</option>${k.map(c => `<option value='${c.id}'${c.id === x.class_id ? ' selected' : ''}>${E(c.name)}</option>`).join('')}</select></label></div>
<div class='sform-foot'><button class='btn p' type='submit'>Save</button></div></form>`;
}

function newStudentForm() {
    const dir = SC.dir || {}, uni = UNI();
    return `<h2>Add a student</h2><p class='sub'>They get an email with a temporary password and choose their own when they first sign in. If email isn't working, you'll see the password here to pass on.</p>
<form class='sform' data-stsave><div class='sgrid'>${fieldHtml({ key: 'name', label: 'Full name', required: true })}${fieldHtml({ key: 'email', label: 'Email', required: true })}
${uni ? `<label class='fl'>Department<select name='department' required><option value=''>Choose…</option>${(dir.departments || []).map(d => `<option>${E(d.name)}</option>`).join('')}</select></label>
${fieldHtml({ key: 'level', label: 'Level', type: 'select', options: ['100', '200', '300', '400', '500', '600', '700', '800'], required: true }, '100')}`
        : (dir.classes || []).length ? `<label class='fl'><span class='fl-l'>${W('Class')} <span class='opt'>optional</span></span><select name='class_id'><option value=''>Not in a ${W('class')} yet</option>${dir.classes.map(c => `<option value='${c.id}'>${E(c.name)}</option>`).join('')}</select></label>`
            : `<div class='fl'><span class='fl-l'>${W('Class')}</span><p class='sub' style='margin:0'>No ${W('class')}es yet. <button type='button' class='slink' data-gotoclasses>Create one first</button>, or add the student now and put them in a ${W('class')} later.</p></div>`}
${fieldHtml({ key: 'matric', label: `${uni ? 'Matric' : 'Admission'} number (leave empty to number automatically)` })}</div>
${uni && !(dir.departments || []).length ? `<p class='sub'>Add departments on the Course catalogue page first.</p>` : ''}
<h3 class='sfh'>${W('Parent')} <span class='opt'>optional</span></h3><p class='sub' style='margin:0 0 10px'>${UNI() ? 'A parent or sponsor' : 'A parent or guardian'} who should pay fees and see results. If the email already has a ${W('parent')} account, this student is added to it.</p>
<div class='sgrid'>${(fieldHtml({ key: 'parent_name', label: 'Name' }) + fieldHtml({ key: 'parent_email', label: 'Email' }) + fieldHtml({ key: 'parent_phone', label: 'Phone' })
        + fieldHtml({ key: 'relation', label: 'Relation', type: 'select', options: ['Mother', 'Father', 'Guardian', 'Sponsor'] }, 'Mother')).replace(/ <span class='opt'>optional<\/span>/g, '')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>Create account</button></div></form>`;
}

const importStudentsForm = () => `<h2>Import students</h2><p class='sub'>A CSV with a header row. Columns: <b>name</b>, <b>email</b>, ${UNI() ? '<b>department</b>, <b>level</b>' : '<b>class</b> (optional, must match a class name)'}, and <b>matric</b> (optional). To add a ${W('parent')} too: <b>parent_name</b>, <b>parent_email</b>, <b>parent_phone</b>, <b>relation</b>. Everyone is emailed a temporary password.</p>
<form class='sform' data-stimport><input type='file' accept='.csv,text/csv' data-stfile><textarea class='ans' name='csv' rows='8' placeholder='${UNI() ? 'name,email,department,level\nAda Obi,ada@example.com,Computer Science,100' : 'name,email,class\nAda Obi,ada@example.com,JSS 1A'}'></textarea>
<div class='sform-foot'><button class='btn p' type='submit'>Import</button></div></form>`;

// After adding a student (and maybe a parent): passwords to pass on when email isn't working.
function accountsCreated(list, problem) {
    const handOver = list.filter(a => a.temporary_password && !a.emailed);
    if (!handOver.length && !problem) {
        closeModal();
        const p = list.find(a => a.who !== 'Student');
        return toast(`${list[0].name} added${p ? (p.linked ? ` and linked to ${p.name}'s existing account` : ` with ${p.name}`) : ''}. ${handOver.length ? '' : 'Sign-in details have been emailed.'}`);
    }
    openModal(`<h2>Account${list.length > 1 ? 's' : ''} created</h2>${problem ? `<p class='ureg-bad card'>The student was added, but the ${W('parent')} wasn't: ${E(problem)} Add them with “Add ${W('parent')}”.</p>` : ''}
${handOver.length ? `<p>Email isn't working, so share these temporary passwords yourself. They choose a new one when they first sign in. This is shown only once.</p><div class='stud-skip'>${handOver.map(a => `<div class='sline'><span><b>${E(a.who)}</b> · ${E(a.name)} <span class='sub'>${E(a.email)}</span></span><code>${E(a.temporary_password)}</code></div>`).join('')}</div>` : `<p class='sub'>Sign-in details have been emailed.</p>`}
<div class='sform-foot'><button class='btn p' data-mclose>Done</button></div>`, true);
}

function exportStudents() {
    const s = SC.students || [], uni = UNI();
    const cols = uni ? ['name', 'email', 'matric', 'department', 'level', 'academic_status', 'status'] : ['name', 'email', 'matric', 'class_name', 'status'];
    const cell = v => /[",\n]/.test(v = String(v ?? '')) ? `"${v.replace(/"/g, '""')}"` : v;
    const csv = [[...cols, 'parents'].join(','), ...s.map(x => [...cols.map(k => cell(x[k])), cell(x.parents.map(p => `${p.name} <${p.email}>`).join('; '))].join(','))].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    a.download = 'students.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function profileFormBody(x) {
    const dir = SC.dir || {};
    return `<p class='sub'>Changing the department or level moves the student into that level group.</p><form class='sform' data-uprofsave='${x.id}'><div class='sgrid'>
${fieldHtml({ key: 'matric', label: 'Matric number' }, x.matric)}
<label class='fl'>Department<select name='department'><option value=''>Choose…</option>${(dir.departments || []).map(d => `<option${d.name === x.department ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select></label>
${fieldHtml({ key: 'level', label: 'Level', type: 'select', options: ['100', '200', '300', '400', '500', '600', '700', '800'] }, x.level)}
${fieldHtml({ key: 'programme', label: 'Programme (if different from the department’s)' }, x.programme)}
${fieldHtml({ key: 'entry_mode', label: 'Mode of entry', type: 'select', options: ['UTME', 'Direct Entry', 'Transfer', 'Pre-degree', 'Postgraduate'] }, x.entry_mode)}
${fieldHtml({ key: 'entry_session', label: 'Year of entry (session)' }, x.entry_session)}
${fieldHtml({ key: 'academic_status', label: 'Academic status', type: 'select', options: ['Active', 'Probation', 'Suspended studies', 'Deferred', 'Withdrawn', 'Rusticated', 'Graduated'], required: true }, x.academic_status)}
<label class='fl'><span class='fl-l'>Level adviser <span class='opt'>optional</span></span><select name='adviser_id'><option value=''>None</option>${(dir.staff || []).map(s => `<option value='${s.id}'${s.id === x.adviser_id ? ' selected' : ''}>${E(s.name)}</option>`).join('')}</select></label></div>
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
    return `<h2>Add a ${W('parent')}</h2><p class='sub'>${UNI() ? 'Parents (or other sponsors) sign in to pay fees and follow results and CGPA. If the email already has a parent account, the student is added to it.' : 'Parents sign in to pay fees, see attendance and read report cards. If the email already has a parent account, the child is added to it.'}</p>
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
    if (t.closest('[data-termnew]') || (x = t.closest('[data-termopen]'))) {
        openModal(termForm(x ? (SC.terms || []).find(k => k.id === x.dataset.termopen) : null));
        return;
    }
    if (x = t.closest('[data-stopen]')) {
        await needDir();
        const st = (SC.students || []).find(s => s.id === x.dataset.stopen);
        if (st) openModal(studentPanel(st), true);
        return;
    }
    if (t.closest('[data-gotoclasses]')) { closeModal(); TAB.stud = 'classes'; redrawSchool('sstud'); return; }
    if (t.closest('[data-stnew]')) { await needDir(); openModal(newStudentForm(), true); return; }
    if (t.closest('[data-simp]')) { openModal(importStudentsForm(), true); return; }
    if (t.closest('[data-sexp]')) { exportStudents(); return; }
    if (x = t.closest('[data-ststatus]')) {
        const [id, status] = x.dataset.ststatus.split(':');
        if (status === 'Disabled' && !confirm('Switch this account off? They are signed out at once and cannot sign in until you switch it back on. Their records stay.')) return;
        if (await attempt(() => api.post(`/api/school/accounts/${id}/status`, { status }), { success: status === 'Disabled' ? 'Account switched off' : 'Account switched back on' })) {
            closeModal(); drop('students'); redrawSchool('sstud');
        }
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
        const r = await attempt(() => id ? api.put('/api/school/terms/' + id, v) : api.post('/api/school/terms', v), { success: W('Term') + ' saved' });
        if (r) {
            closeModal(); drop('terms', 'overview', 'sdash', 'ureg', 'myfees'); redrawSchool(currentPage);
            if (r.started) openModal(`<h2>${E(r.label)} has started</h2><p>${UNI()
                ? 'Students have left last semester’s course spaces. They keep their past work, and are put back in each course they register for this semester. Last semester’s tests no longer count towards CA.'
                : `Courses carry on with each ${W('class')}. Last term’s tests no longer count towards CA, and stay viewable.`}</p>
<p><b>Check the timetable:</b> lessons and class times carry over from last ${W('term')}. If any have changed, update them on the Courses page.</p>
<div class='sform-foot'><button class='btn p' data-mclose data-v='${ME.role === 'admin' && !UNI() ? 'acourse' : 'scourse'}'>Review class times</button><button class='btn' data-mclose>Later</button></div>`);
        }
    } else if (f = e.target.closest('[data-uprofsave]')) {
        e.preventDefault();
        if (await attempt(() => api.put(`/api/school/students/${f.dataset.uprofsave}/profile`, formValues(f)), { success: 'Saved' })) {
            closeModal(); drop('students', 'classes', 'dir'); redrawSchool('sstud');
        }
    } else if (f = e.target.closest('[data-stsave]')) {
        e.preventDefault();
        const r = await attempt(() => api.post('/api/school/students', formValues(f)));
        if (!r) return;
        drop('students', 'classes', 'dir'); redrawSchool('sstud');
        accountsCreated([{ ...r, who: 'Student' }, ...(r.parent ? [{ ...r.parent, who: W('Parent'), linked: !r.parent.created }] : [])], r.parent_error);
    } else if (f = e.target.closest('[data-stimport]')) {
        e.preventDefault();
        const r = await attempt(() => api.post('/api/school/students/import', { csv: formValues(f).csv }));
        if (!r) return;
        drop('students', 'classes', 'dir'); redrawSchool('sstud');
        const notEmailed = r.created.flatMap(c => [c, ...(c.parent && c.parent.created ? [{ ...c.parent, name: c.parent.name + ' (' + W('parent') + ')' }] : [])]).filter(c => c.temporary_password && !c.emailed);
        openModal(`<h2>${plural(r.created.length, 'student')} added</h2>${r.skipped.length ? `<p class='sub'>${plural(r.skipped.length, 'row')} skipped:</p><div class='stud-skip'>${r.skipped.slice(0, 30).map(x => `<div class='sline'><span>${E(x.name || '(no name)')}</span><span class='sub'>${E(x.problem)}</span></div>`).join('')}</div>` : ''}
${notEmailed.length ? `<p>Email isn't working, so share these temporary passwords yourself. They choose a new one at first sign-in. This list is shown only once.</p><div class='stud-skip'>${notEmailed.map(c => `<div class='sline'><span>${E(c.name)} <span class='sub'>${E(c.email)}</span></span><code>${E(c.temporary_password)}</code></div>`).join('')}</div>` : r.created.length ? `<p class='sub'>Each student has been emailed their sign-in details.</p>` : ''}
<div class='sform-foot'><button class='btn p' data-mclose>Done</button></div>`, true);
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

document.addEventListener('change', e => {
    if (e.target.matches('[data-studg]')) { TAB.studg = e.target.value; redrawSchool('sstud'); }
    if (e.target.matches('[data-stfile]') && e.target.files[0]) {
        const r = new FileReader(), t = e.target;
        r.onload = () => { t.closest('form').querySelector('[name=csv]').value = r.result; };
        r.readAsText(t.files[0]);
    }
});
