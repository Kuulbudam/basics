// ======================================================================
// uni-student.js
// University students: course registration for the semester (ureg) and
// their results, GPA/CGPA, carryovers and lecture attendance (umine).
// Also the two views other pages reuse: registrationHtml() (staff register
// a student from the Courses page) and transcriptHtml() (results pages,
// sponsors, the Registrar).
// ======================================================================

const gp = n => n == null ? '—' : Number(n).toFixed(2);

pages.ureg = () => {
    const d = load('ureg', '/api/school/uni/registration', 'ureg');
    if (!d) return loading('Course registration');
    if (d.error) return failed('Course registration', d);
    return pageHeader('Course registration', `${E(d.term.label)} · ${d.student.department ? E(d.student.department) + ' · ' : ''}${d.student.level ? E(d.student.level) + ' level' : ''}`) + registrationHtml(d, false);
};

// staff: true when an adviser or registry officer registers for the student
function registrationHtml(d, staff) {
    const regs = d.registered.filter(r => r.status !== 'rejected');
    const chosen = new Set(regs.map(r => r.course_id));
    if (!regs.length && !staff) {
        d.offered.filter(c => c.kind !== 'Elective').forEach(c => chosen.add(c.id));
        d.carryovers.forEach(c => chosen.add(c.id));
    }
    const carry = new Set(d.carryovers.map(c => c.id));
    d.carryovers.forEach(c => chosen.add(c.id));
    const locked = id => !staff && (carry.has(id) || regs.some(r => r.course_id === id && r.status === 'approved'));
    const statusOf = id => (d.registered.find(r => r.course_id === id) || {}).status;
    const row = (c, carry) => `<label class='ureg-c'><input type='checkbox' name='c-${c.id}' data-units='${c.units}' ${chosen.has(c.id) ? 'checked' : ''} ${locked(c.id) || (!d.open && !staff) ? 'disabled' : ''}><span class='ureg-code'>${E(c.code)}</span><span class='ureg-t'>${E(c.title)}${carry ? ' ' + pill('Carryover', 'bad') : c.kind !== 'Core' ? ` <span class='sub'>${E(c.kind)}</span>` : ''}</span><span class='ureg-u'>${c.units} u</span>${statusOf(c.id) ? pill(statusOf(c.id) === 'approved' ? 'Approved' : statusOf(c.id) === 'pending' ? 'Waiting' : 'Returned') : '<span></span>'}</label>`;
    const units = [...chosen].reduce((n, id) => n + (([...d.offered, ...d.carryovers, ...d.others].find(c => c.id === id) || {}).units || 0), 0);
    const rejected = d.registered.find(r => r.status === 'rejected' && r.note);
    const banner = d.status === 'approved' ? `<div class='card ureg-ok'>${icon('check', 18)} <span>Your registration is approved${d.adviser ? ' by your adviser' : ''}. You can still ask your level adviser to add or drop a course.</span></div>`
        : d.status === 'pending' ? `<div class='card ureg-wait'><b>Waiting for your level adviser</b><span class='sub'>${d.adviser ? E(d.adviser) + ' has been told.' : 'Your adviser or HoD approves registrations.'} You can still change courses until then.</span></div>`
            : rejected ? `<div class='card ureg-bad'><b>Your adviser sent this back</b><span class='sub'>${E(rejected.note)}</span></div>` : '';
    return `${staff ? `<h2>${E(d.student.name)}</h2><p class='sub'>${E(d.term.label)} · ${E(d.student.matric || '')} · ${E(d.student.department)} ${E(d.student.level)}${d.student.level ? 'L' : ''}</p>` : banner}
${!d.open && !staff ? `<div class='card ureg-bad'><b>Registration is closed</b><span class='sub'>Ask your level adviser if you need to change your courses.</span></div>` : ''}
<form class='sform ureg' data-uregsave='${staff ? d.student.id : ''}' data-max='${d.max_units}' data-min='${d.min_units}'>
<div class='ureg-meter card'><div class='row' style='justify-content:space-between'><b><span data-uregunits>${units}</span> of ${d.max_units} units</b><span class='sub'>Minimum ${d.min_units}</span></div>${!staff && d.carryovers.length ? `<p class='sub ureg-rule'>If your carryovers take you over ${d.max_units} units, your registration goes to your HoD. Meet them to agree which courses to drop.</p>` : ''}<div class='ureg-bar'><i data-uregbar style='width:${Math.min(100, pct(units, d.max_units))}%'></i></div></div>
${d.carryovers.length ? `<h3 class='sfh'>Carryovers</h3><p class='sub'>${staff ? 'Courses this student has not passed yet that run this semester. They come first.' : 'Courses you have not passed yet that run this semester. They are registered for you first and can’t be dropped here.'}</p><div class='ureg-l'>${d.carryovers.map(c => row(c, true)).join('')}</div>` : ''}
<h3 class='sfh'>${d.student.level ? E(d.student.level) + ' level' : 'Your level'} · ${E(d.term.semester)} semester</h3>
<div class='ureg-l'>${d.offered.map(c => row(c)).join('') || empty('No courses are listed for your department and level this semester yet.')}</div>
<details class='ureg-more'${d.others.some(c => chosen.has(c.id)) ? ' open' : ''}><summary>Electives and courses from other departments</summary><input class='ssearch' type='search' placeholder='Search by code or title' data-uregq aria-label='Search courses' style='margin:10px 0'><div class='ureg-l'>${d.others.map(c => row(c)).join('') || empty('No other courses this semester.')}</div></details>
${d.open || staff ? `<div class='sform-foot'><button class='btn p' type='submit'>${staff ? 'Save registration' : d.status === 'none' ? 'Submit for approval' : 'Update registration'}</button><span class='sub' data-uregwarn></span></div>` : ''}</form>`;
}

pages.umine = () => {
    const d = load('umine', '/api/school/uni/me', 'umine');
    if (!d) return loading('Results');
    if (d.error) return failed('Results', d);
    return pageHeader('Results', `${E(d.student.programme || d.student.department)} · ${d.student.level ? E(d.student.level) + ' level' : ''}`) + academicsHtml(d, true);
};

// The student's own view; the sponsor pages use it too (self = false).
function academicsHtml(d, self) {
    const last = d.terms[d.terms.length - 1];
    return `<div class='kpis'>
<div class='card kpi'><div class='sub'>CGPA</div><div class='big'>${gp(d.cgpa)}</div><div class='sub'>out of 5.00</div></div>
<div class='card kpi'><div class='sub'>Last semester GPA</div><div class='big'>${gp(last && last.gpa)}</div><div class='sub'>${last ? E(last.label) : 'No results yet'}</div></div>
<div class='card kpi'><div class='sub'>Class of degree so far</div><div class='big ukpi-s'>${E(d.degree_class || '—')}</div><div class='sub'>${plural(d.units_passed, 'unit')} passed</div></div>
<div class='card kpi'><div class='sub'>Standing</div><div class='big ukpi-s'>${E(d.standing || '—')}</div><div class='sub'>${plural(d.carryovers.length, 'carryover')}</div></div></div>
${d.carryovers.length ? `<div class='card ureg-bad'><b>Carryovers</b><span class='sub'>${d.carryovers.map(c => `${E(c.code)} (${c.units} u)`).join(' · ')}. ${self ? 'Register them when they next run.' : ''}</span></div>` : ''}
${d.attendance && d.attendance.length ? `<div class='card stable'><b>${self ? 'Your' : 'Their'} courses this semester</b><p class='sub' style='margin:2px 0 8px'>Attendance is marked by each lecturer. Below ${d.min_attendance}% ${self ? 'you' : 'a student'} may not be allowed to sit the exam. Test average is from marked tests and assignments so far.</p>
<table class='tb ucur'><thead><tr><th>Course</th><th class='nr'>Units</th><th>Attendance</th><th>Test average</th>${self ? '<th></th>' : ''}</tr></thead><tbody>${d.attendance.map(a => `<tr><td><b>${E(a.code)}</b> <span class='sub'>${E(a.title)}</span></td><td class='nr'>${a.units ?? ''}</td><td>${a.rate == null ? `<span class='sub'>Not marked yet</span>` : pill(a.rate + '%', a.rate < d.min_attendance ? 'bad' : a.rate < 85 ? 'wait' : 'ok') + (a.present != null && a.held ? ` <span class='sub'>${a.present} of ${a.held}</span>` : '')}</td><td>${a.test_average == null ? `<span class='sub'>${a.tests ? 'Not marked yet' : 'No tests yet'}</span>` : `<b>${a.test_average}%</b> <span class='sub'>${plural(a.tests, 'test')}</span>`}</td>${self ? `<td class='ar'>${a.space_id ? `<button class='btn sm' data-ucspace='${a.space_id}'>Open course</button>` : ''}</td>` : ''}</tr>`).join('')}</tbody></table></div>` : ''}
${d.terms.length ? d.terms.slice().reverse().map(t => termTable(t)).join('') : `<div class='card'>${empty('No results have been released yet. Results appear here once Senate approves them.')}</div>`}
${d.terms.length ? `<div class='sform-foot noprint'><button class='btn' data-utrans='${d.student.id}'>Statement of result</button></div>` : ''}`;
}

function termTable(t) {
    return `<div class='card stable utt'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><b>${E(t.label)}</b><span class='sub'>GPA <b>${gp(t.gpa)}</b> · CGPA <b>${gp(t.cgpa)}</b></span></div>
<table class='tb'><thead><tr><th>Code</th><th>Course</th><th class='nr'>Units</th><th class='nr'>Score</th><th>Grade</th><th class='nr'>Points</th></tr></thead><tbody>${t.courses.map(c => `<tr><td><b>${E(c.code)}</b></td><td>${E(c.title)}${c.released === false ? ' ' + pill('Not released', 'wait') : ''}</td><td class='nr'>${c.units}</td><td class='nr'>${c.total ?? '—'}</td><td>${pill(c.grade, c.point > 0 ? (c.point >= 4 ? 'ok' : 'n') : 'bad')}</td><td class='nr'>${c.credit_points}</td></tr>`).join('')}</tbody>
<tfoot><tr><td colspan='2'>Total</td><td class='nr'>${t.tcu}</td><td></td><td></td><td class='nr'>${t.tcp}</td></tr></tfoot></table></div>`;
}

function transcriptHtml(t) {
    const s = t.student;
    return `<div class='utr'><div class='srep-h'><div><b class='srep-s'>${E(s.school)}</b><div class='sub'>${t.provisional ? 'Provisional statement of result · includes results still being approved' : 'Statement of result · Senate-approved results only'}</div></div>${t.provisional ? pill('Provisional', 'wait') : pill('Official record', 'ok')}</div>
<div class='srep-who'><div><span class='sub'>Name</span><b>${E(s.name)}</b></div><div><span class='sub'>Matric no.</span><b>${E(s.matric || '—')}</b></div><div><span class='sub'>Programme</span><b>${E(s.programme || '—')}</b></div><div><span class='sub'>Department</span><b>${E(s.department || '—')}</b></div><div><span class='sub'>Faculty</span><b>${E(s.faculty || '—')}</b></div><div><span class='sub'>Level</span><b>${E(s.level || '—')}</b></div><div><span class='sub'>Entry</span><b>${E([s.entry_mode, s.entry_session].filter(Boolean).join(', ') || '—')}</b></div><div><span class='sub'>Status</span><b>${E(s.academic_status)}</b></div></div>
${t.terms.map(termTable).join('') || empty('No results yet.')}
<div class='srep-who'><div><span class='sub'>Units taken</span><b>${t.ctcu}</b></div><div><span class='sub'>Units passed</span><b>${t.units_passed}</b></div><div><span class='sub'>CGPA</span><b>${gp(t.cgpa)}</b></div><div><span class='sub'>Class of degree</span><b>${E(t.degree_class || '—')}</b></div><div><span class='sub'>Outstanding</span><b>${t.carryovers.map(c => E(c.code)).join(', ') || 'None'}</b></div></div>
<p class='sub'>Printed ${fmtDay(t.issued_at)}. Grade points: A 5, B 4, C 3, D 2, E 1, F 0 unless the university set its own scale.</p>
<div class='sform-foot noprint'><button class='btn' data-print>Print or save as PDF</button></div></div>`;
}

async function openTranscript(id, provisional) {
    const t = await attempt(() => api.get(`/api/school/uni/transcript/${id}${provisional ? '?provisional=true' : ''}`));
    if (t) openModal(transcriptHtml(t) + (ME.role !== 'student' && ME.role !== 'parent' ? `<label class='kp noprint' style='margin-top:10px'><input type='checkbox' data-utransprov='${id}' ${provisional ? 'checked' : ''}><span>Include results still being approved (provisional)</span></label>` : ''), true);
}

// ---------------------------------------------------------------- events
function uregUnits(form) {
    let n = 0;
    form.querySelectorAll('input[type=checkbox][data-units]').forEach(b => { if (b.checked) n += Number(b.dataset.units) || 0; });
    const max = Number(form.dataset.max), min = Number(form.dataset.min);
    form.querySelector('[data-uregunits]').textContent = n;
    const bar = form.querySelector('[data-uregbar]');
    bar.style.width = Math.min(100, pct(n, max)) + '%';
    bar.classList.toggle('over', n > max);
    const warn = form.querySelector('[data-uregwarn]');
    if (warn) warn.textContent = n > max ? `${n - max} units over the limit. ${form.dataset.uregsave ? 'Only an HoD can approve this.' : 'Your HoD must approve this; you may be asked to drop a course.'}` : n && n < min ? `${min - n} units under the usual minimum` : '';
}

document.addEventListener('change', e => {
    if (e.target.matches('.ureg input[data-units]')) uregUnits(e.target.closest('form'));
    if (e.target.matches('[data-utransprov]')) openTranscript(e.target.dataset.utransprov, e.target.checked);
});

document.addEventListener('input', e => {
    if (!e.target.matches('[data-uregq]')) return;
    const q = e.target.value.toLowerCase();
    e.target.closest('details').querySelectorAll('.ureg-c').forEach(l => { l.hidden = q && !l.textContent.toLowerCase().includes(q); });
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-uregsave]');
    if (!f) return;
    e.preventDefault();
    const ids = [...f.querySelectorAll('input[type=checkbox][data-units]')].filter(b => b.checked).map(b => b.name.slice(2));
    const student = f.dataset.uregsave;
    const r = await attempt(() => api.post('/api/school/uni/registration', { course_ids: ids, student_id: student || undefined }));
    if (!r) return;
    toast(r.warnings && r.warnings.length ? r.warnings.join(' ') : student ? 'Registration saved' : 'Sent to your level adviser');
    if (student) { closeModal(); drop('uqueue', 'ucourses'); redrawSchool('scourse'); }
    else { SC.ureg = r; redrawSchool('ureg'); }
});

document.addEventListener('click', e => {
    const x = e.target.closest('[data-utrans]');
    if (x) openTranscript(x.dataset.utrans, false);
    const sp = e.target.closest('[data-ucspace]');
    if (sp) {
        // Open the course's teaching space on the Courses page (lessons, tests, assignments).
        const i = (typeof COURSES !== 'undefined' ? COURSES : []).findIndex(c => c[5] === sp.dataset.ucspace);
        if (i >= 0) openCourseRow = i;
        showPage('courses');
    }
});
