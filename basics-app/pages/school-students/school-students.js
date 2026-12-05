// ======================================================================
// school-students.js
// Students with their class and parents, classes (with form teacher and
// members), the school's terms, and parent accounts linked to children.
// ======================================================================

pages.sstud = () => {
    const tab = TAB.stud || 'students';
    const editing = can('students', 'edit');
    const head = pageHeader('Students', 'Students, their classes and parents, and the school terms.',
        editing ? (tab === 'classes' ? `<button class='btn p' data-knew>${icon('plus', 16)} New class</button>` : tab === 'terms' ? `<button class='btn p' data-tnew>${icon('plus', 16)} New term</button>` : `<button class='btn p' data-pnew>${icon('plus', 16)} Add parent</button>`) : '')
        + tabsBar('stud', [['students', 'Students'], ['classes', 'Classes'], ['terms', 'Terms']], tab);
    if (tab === 'classes') {
        const k = load('classes', '/api/school/classes', 'sstud');
        if (!k) return head + loading('', '');
        return head + (k.length ? `<div class='skls'>${k.map(c => `<button class='card skl' data-kopen='${c.id}'><b>${E(c.name)}</b><span class='sub'>${E(c.section || 'No section')}</span><span class='skl-n'>${c.size}<span class='sub'> students</span></span><span class='sub'>${c.form_teacher ? 'Form teacher: ' + E(c.form_teacher) : 'No form teacher yet'}</span></button>`).join('')}</div>` : `<div class='card'>${empty('No classes yet. Create classes such as JSS 1A, then add students to them.')}</div>`);
    }
    if (tab === 'terms') {
        const t = load('terms', '/api/school/terms', 'sstud');
        if (!t) return head + loading('', '');
        return head + `<div class='card stable'>${t.length ? `<table class='tb'><thead><tr><th>Session</th><th>Term</th><th>Starts</th><th>Ends</th><th></th></tr></thead><tbody>${t.map(x => `<tr><td>${E(x.session)}</td><td>${E(x.name)} ${x.current ? pill('Current', 'ok') : ''}</td><td>${x.starts_on ? fmtDay(x.starts_on) : ''}</td><td>${x.ends_on ? fmtDay(x.ends_on) : ''}</td><td class='ar'>${editing ? `<button class='btn sm' data-topen='${x.id}'>Edit</button>` : ''}</td></tr>`).join('')}</tbody></table>` : empty('No terms yet. Add the current term so fees, attendance and results know which term they belong to.')}</div>`;
    }
    const s = load('students', '/api/school/students', 'sstud');
    if (!s) return head + loading('', '');
    if (s.error) return head + empty(s.error);
    const q = (TAB.studq || '').toLowerCase();
    const shown = s.filter(x => !q || (x.name + x.matric + x.class_name + x.parents.map(p => p.name).join(' ')).toLowerCase().includes(q));
    return head + `<div class='sbar'><span class='sub'>${s.length} students · ${s.filter(x => !x.class_name).length} without a class</span><input class='ssearch' type='search' placeholder='Search students' value='${E(TAB.studq || '')}' data-studq aria-label='Search students'></div>
<div class='card stable'>${shown.length ? `<table class='tb'><thead><tr><th>Student</th><th>Admission no.</th><th>Class</th><th>Parents</th></tr></thead><tbody>${shown.map(x => `<tr><td><b>${E(x.name)}</b><div class='sub'>${E(x.email)}</div></td><td>${E(x.matric)}</td><td>${x.class_name ? E(x.class_name) : `<span class='sub'>None</span>`}</td><td>${x.parents.map(p => `<div>${E(p.name)} <span class='sub'>${E(p.relation)}${p.phone ? ' · ' + E(p.phone) : ''}</span>${editing ? ` <button class='slink' data-punlink='${p.id}:${x.id}' aria-label='Unlink ${E(p.name)}'>Unlink</button>` : ''}</div>`).join('') || `<span class='sub'>None linked</span>`}</td></tr>`).join('')}</tbody></table>` : empty('No students match.')}</div>`;
};

function classForm(k) {
    const dir = SC.dir || {}, members = new Set(k ? k.students : []);
    return `<h2>${k ? E(k.name) : 'New class'}</h2><form class='sform' data-ksave='${k ? k.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'name', label: 'Class name', required: true }, k ? k.name : '')}${fieldHtml({ key: 'section', label: 'Section (e.g. Junior, Senior, Primary)' }, k ? k.section : '')}
${fieldHtml({ key: 'form_teacher_id', label: 'Form teacher', type: 'staff' }, k ? k.form_teacher_id : '', dir)}</div>
<h3 class='sfh'>Students</h3><p class='sub'>A student belongs to one class; ticking moves them here.</p><input class='ssearch' type='search' placeholder='Filter' data-kfilter aria-label='Filter students' style='margin:8px 0'>
<div class='kpick'>${(dir.students || []).map(s => `<label class='kp'><input type='checkbox' name='st-${s.id}' ${members.has(s.id) ? 'checked' : ''}><span>${E(s.name)}</span><span class='sub'>${E(s.class_name || '')}</span></label>`).join('') || empty('No students in the school yet.')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>${k ? 'Save class' : 'Create class'}</button>${k && can('students', 'approve') ? `<button class='btn danger' type='button' data-kdel='${k.id}'>Delete class</button>` : ''}</div></form>`;
}

function termForm(t) {
    return `<h2>${t ? 'Edit term' : 'New term'}</h2><form class='sform' data-tsave='${t ? t.id : ''}'><div class='sgrid'>
${fieldHtml({ key: 'session', label: 'Session (e.g. 2026/2027)', required: true }, t ? t.session : '')}${fieldHtml({ key: 'name', label: 'Term', type: 'select', options: ['First term', 'Second term', 'Third term'], required: true }, t ? t.name : '')}
${fieldHtml({ key: 'starts_on', label: 'Starts', type: 'date' }, t ? t.starts_on : '')}${fieldHtml({ key: 'ends_on', label: 'Ends', type: 'date' }, t ? t.ends_on : '')}</div>
<label class='kp' style='margin:6px 0 4px'><input type='checkbox' name='current' ${!t || t.current ? 'checked' : ''}><span>This is the current term</span></label>
<div class='sform-foot'><button class='btn p' type='submit'>Save term</button></div></form>`;
}

function parentForm() {
    const dir = SC.dir || {};
    return `<h2>Add a parent</h2><p class='sub'>Parents sign in to pay fees, see attendance and read report cards. If the email already has a parent account, the child is added to it.</p>
<form class='sform' data-psave><div class='sgrid'>${fieldHtml({ key: 'name', label: 'Full name', required: true })}${fieldHtml({ key: 'email', label: 'Email', required: true })}${fieldHtml({ key: 'phone', label: 'Phone' })}
${fieldHtml({ key: 'relation', label: 'Relation', type: 'select', options: ['Mother', 'Father', 'Guardian', 'Sponsor'] }, 'Mother')}</div>
<h3 class='sfh'>Children</h3><input class='ssearch' type='search' placeholder='Filter' data-kfilter aria-label='Filter students' style='margin:8px 0'><div class='kpick'>${(dir.students || []).map(s => `<label class='kp'><input type='checkbox' name='ch-${s.id}'><span>${E(s.name)}</span><span class='sub'>${E(s.class_name || '')}</span></label>`).join('')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>Create parent account</button></div></form>`;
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
        const body = { name: v.name, section: v.section, form_teacher_id: v.form_teacher_id, students: (SC.dir.students || []).filter(s => v['st-' + s.id]).map(s => s.id) };
        if (await attempt(() => id ? api.put('/api/school/classes/' + id, body) : api.post('/api/school/classes', body), { success: 'Class saved' })) {
            closeModal(); drop('classes', 'dir', 'students'); redrawSchool('sstud');
        }
    } else if (f = e.target.closest('[data-tsave]')) {
        e.preventDefault();
        const v = formValues(f), id = f.dataset.tsave;
        if (await attempt(() => id ? api.put('/api/school/terms/' + id, v) : api.post('/api/school/terms', v), { success: 'Term saved' })) {
            closeModal(); drop('terms', 'overview'); redrawSchool('sstud');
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
