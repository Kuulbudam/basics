// ======================================================================
// school-settings.js  (admins)
// Whether this is a secondary school or a university, and the academic
// settings that follow: CA and exam split, grading scale (with grade points
// at a university), unit limits, registration window, exam attendance
// minimum, probation line, positions and absence alerts. Also the sessions
// and terms/semesters (start a new one here).
// ======================================================================

pages.sset = () => {
    const d = load('sset', '/api/school/settings', 'sset');
    const title = UNI() ? 'University settings' : 'School settings';
    if (!d) return loading(title);
    if (d.error) return failed(title, d);
    const uni = d.institution === 'university';
    const kinds = [['secondary', 'Secondary school', 'Terms and classes, subjects, report cards with a principal’s comment, parents, class registers.'],
        ['university', 'University', 'Sessions and semesters, faculties and departments, course registration with unit limits, GPA and CGPA, HoD → Dean → Senate approval, transcripts, parents.']];
    const rows = [...d.grades, ...Array(Math.max(0, 8 - d.grades.length)).fill(null)];
    const num = (k, l, v, step = 1) => `<label class='fl'>${E(l)}<input type='number' name='${k}' value='${v}' step='${step}' min='0'></label>`;
    const tick = (k, l, on) => `<label class='kp'><input type='checkbox' name='${k}' ${on ? 'checked' : ''}><span>${E(l)}</span></label>`;
    const terms = load('terms', '/api/school/terms', 'sset');
    const termCard = `<div class='card sset-terms' id='sset-terms'><div class='row' style='justify-content:space-between;gap:10px;flex-wrap:wrap'><div><b>Sessions and ${W('terms')}</b><p class='sub' style='margin:2px 0 0'>${uni ? 'Registration, fees, lecture attendance and results all belong to the current semester. Start the next one here when it begins.' : 'Fees, attendance and results all belong to the current term. Start the next one here when it begins.'}</p></div><button class='btn p' data-termnew>${icon('plus', 16)} Start a new ${W('term')}</button></div>
${!terms ? skeleton() : terms.error ? empty(terms.error) : terms.length ? `<table class='tb'><thead><tr><th>Session</th><th>${W('Term')}</th><th>Starts</th><th>Ends</th><th></th></tr></thead><tbody>${terms.map(x => `<tr><td>${E(x.session)}</td><td>${E(x.name)} ${x.current ? pill('Current', 'ok') : ''}</td><td>${x.starts_on ? fmtDay(x.starts_on) : ''}</td><td>${x.ends_on ? fmtDay(x.ends_on) : ''}</td><td class='ar'><button class='btn sm' data-termopen='${x.id}'>Edit</button></td></tr>`).join('')}</tbody></table>`
        : `<div class='sset-none'>${empty(`No ${W('term')} has been started yet. Start the current one so ${uni ? 'students can register courses and' : ''} fees, attendance and results know where they belong.`)}</div>`}</div>`;
    return pageHeader(title, 'Only admins see this page.') + termCard + `<div class='card'><b>Type of institution</b><p class='sub' style='margin:2px 0 12px'>This changes the words, the menus and how results work for everyone in ${E(SCHOOL ? SCHOOL.name : 'the school')}.</p>
<div class='sset-k'>${kinds.map(([k, l, dsc]) => `<button class='sset-o${d.institution === k ? ' on' : ''}' data-setkind='${k}' aria-pressed='${d.institution === k}'><span class='sset-r'></span><b>${l}</b><span class='sub'>${dsc}</span></button>`).join('')}</div>
${d.data.results || d.data.course_results ? `<p class='sub'>Results already entered stay stored whichever type you choose.</p>` : ''}</div>
<form class='card sform' data-setsave><b>Scores and grading</b><div class='sgrid'>${num('ca_max', 'Continuous assessment (CA) out of', d.ca_max)}${num('exam_max', 'Exam out of', d.exam_max)}</div>
<table class='tb sset-g'><thead><tr><th>Lowest total</th><th>Grade</th>${uni ? '<th>Grade point</th>' : ''}</tr></thead><tbody>${rows.map((g, i) => `<tr><td><input type='number' name='gmin-${i}' value='${g ? g[0] : ''}' min='0' max='100' step='any' aria-label='Lowest total for grade ${i + 1}'></td><td><input name='ggrade-${i}' value='${g ? E(g[1]) : ''}' maxlength='3' aria-label='Grade ${i + 1}'></td>${uni ? `<td><input type='number' name='gpoint-${i}' value='${g ? g[2] : ''}' min='0' max='10' step='any' aria-label='Grade point ${i + 1}'></td>` : ''}</tr>`).join('')}</tbody></table>
<p class='sub'>Leave a row empty to remove it. The lowest grade must start at 0.${uni ? ' The class of degree uses the five-point CGPA bands: First Class from 4.50, Second Class Upper from 3.50, Second Class Lower from 2.40, Third Class from 1.50, Pass from 1.00.' : ''}</p>
${uni ? `<b class='sset-h'>Registration and standing</b><div class='sgrid'>${num('min_units', 'Fewest units per semester', d.min_units)}${num('max_units', 'Most units per semester', d.max_units)}${num('min_attendance', 'Attendance needed to sit an exam (%)', d.min_attendance)}${num('probation_below', 'Probation when CGPA is below', d.probation_below, 0.01)}</div>${tick('registration_open', 'Course registration is open (students can add and drop courses)', d.registration_open)}`
            : `<b class='sset-h'>Report cards and registers</b>${tick('show_positions', 'Show class positions on report cards', d.positions)}${tick('absence_alerts', 'Tell parents when their child is marked absent', d.absence_alerts)}`}
<div class='sform-foot'><button class='btn p' type='submit'>Save settings</button></div></form>`;
};

document.addEventListener('click', async e => {
    const x = e.target.closest('[data-setkind]');
    if (!x || x.classList.contains('on')) return;
    const uni = x.dataset.setkind === 'university';
    if (!confirm(uni ? 'Switch to a university? Terms become semesters, classes become department-and-level groups, and results move to course registration, GPA and Senate approval.'
        : 'Switch to a secondary school? Semesters become terms, and results move to subjects and report cards.')) return;
    if (await attempt(() => api.put('/api/school/settings', { institution: x.dataset.setkind }), { success: 'Saved. Reloading…' }))
        setTimeout(() => location.reload(), 600);
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-setsave]');
    if (!f) return;
    e.preventDefault();
    const v = formValues(f), body = {};
    ['ca_max', 'exam_max', 'min_units', 'max_units', 'min_attendance', 'probation_below'].forEach(k => { if (k in v) body[k] = v[k]; });
    ['registration_open', 'show_positions', 'absence_alerts'].forEach(k => { if (k in v) body[k] = v[k]; });
    body.grades = [];
    for (let i = 0; 'gmin-' + i in v; i++)
        if (v['ggrade-' + i] && v['gmin-' + i] !== '') body.grades.push([Number(v['gmin-' + i]), v['ggrade-' + i], Number(v['gpoint-' + i] || 0)]);
    const d = await attempt(() => api.put('/api/school/settings', body), { success: 'Settings saved' });
    if (d) { SC.sset = d; INST.min_units = d.min_units; redrawSchool('sset'); }
});
