// ======================================================================
// school-uni-results.js  (universities; the Results page calls uniResults())
// Score sheets per course moving Draft -> HoD -> Dean -> Senate -> Released,
// the senate summary for a department and level (GPA, CGPA, carryovers,
// probation), and transcripts.
// ======================================================================

const STEPS = [['draft', 'Lecturer'], ['submitted', 'HoD'], ['department', 'Dean'], ['faculty', 'Senate'], ['senate', 'Released']];
const stageTone = s => s === 'senate' ? 'ok' : s === 'draft' ? 'n' : 'wait';

function uniResults() {
    const tab = TAB.ur || 'sheets';
    const tabs = [['sheets', 'Score sheets']];
    if (can('results')) tabs.push(['summary', 'Senate summary'], ['transcripts', 'Transcripts']);
    const head = pageHeader('Results', 'Scores move from the lecturer to the HoD, the Dean and Senate. Students see them once Senate approves.') + tabsBar('ur', tabs, tab);
    if (tab === 'summary') return head + summaryView();
    if (tab === 'transcripts') return head + transcriptsView();
    return head + (TAB.ucourse ? sheetView(TAB.ucourse) : boardView());
}

function boardView() {
    const b = load('uboard', '/api/school/uni/results', 'sres');
    if (!b) return loading('', '');
    if (b.error) return `<div class='card'>${empty(b.error)}</div>`;
    const f = TAB.urf || '';
    const mine = b.courses.filter(c => c.waiting_for_me);
    const list = b.courses.filter(c => !f || c.stage === f);
    const row = c => `<tr class='uclick' data-uopen='${c.id}' tabindex='0'><td><b>${E(c.code)}</b>${c.mine ? ' ' + pill('Yours', 'n') : ''}</td><td>${E(c.title)}<div class='sub'>${E(c.department)} · ${c.level ? E(c.level) + 'L' : ''}</div></td><td>${c.lecturer ? E(c.lecturer) : `<span class='sub'>None</span>`}</td><td class='nr'>${c.scored}/${c.registered}</td><td>${pill(c.stage_label, stageTone(c.stage))}</td></tr>`;
    return `<p class='sub' style='margin:-6px 0 14px'>${E(b.term)}</p>
${mine.length ? `<div class='card'><b>Waiting for you</b><table class='tb'><tbody>${mine.map(row).join('')}</tbody></table></div>` : ''}
<div class='ustages'>${[['', 'All', b.courses.length], ...STEPS.map(([k]) => [k, b.stage_labels[k], b.counts[k]])].map(([k, l, n]) => `<button class='ustage${f === k ? ' on' : ''}' data-urf='${k}'><b>${n}</b><span>${E(l)}</span></button>`).join('')}</div>
<div class='card stable'>${list.length ? `<table class='tb'><thead><tr><th>Code</th><th>Course</th><th>Lecturer</th><th class='nr'>Scored</th><th>Stage</th></tr></thead><tbody>${list.map(row).join('')}</tbody></table>` : empty(b.courses.length ? 'No course is at this stage.' : 'No courses run this semester yet. Add them on the Course catalogue page.')}</div>`;
}

function stepper(stage) {
    const at = STEPS.findIndex(s => s[0] === stage);
    return `<ol class='usteps' aria-label='Approval steps'>${STEPS.map(([k, l], i) => `<li class='${i < at ? 'done' : i === at ? 'now' : ''}'><span>${i < at ? icon('check', 13) : i + 1}</span>${E(l)}</li>`).join('')}</ol>`;
}

function sheetView(id) {
    const d = load('usheet:' + id, '/api/school/uni/results/' + id, 'sres');
    const back = `<button class='btn sm' data-uback>${icon('left', 15)} All courses</button>`;
    if (!d) return back + loading('', '');
    if (d.error) return back + `<div class='card'>${empty(d.error)}</div>`;
    const c = d.course, dist = d.distribution, most = Math.max(1, ...Object.values(dist));
    const grades = ['A', 'B', 'C', 'D', 'E', 'F'];
    return `<div class='row' style='justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px'>${back}${pill(d.stage_label, stageTone(d.stage))}</div>
<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b class='ush-t'>${E(c.code)} · ${E(c.title)}</b><div class='sub'>${c.units} units · ${E(c.department)} · ${c.level ? E(c.level) + 'L' : ''} · ${E(d.term)}${c.lecturer ? ' · ' + E(c.lecturer) : ''}</div></div></div>${stepper(d.stage)}</div>
<div class='kpis'><div class='card kpi'><div class='sub'>Students</div><div class='big'>${d.rows.length}</div><div class='sub'>${d.pending_registrations ? plural(d.pending_registrations, 'registration') + ' not approved yet' : 'registered and approved'}</div></div>
<div class='card kpi'><div class='sub'>Average</div><div class='big'>${d.average ?? '—'}</div><div class='sub'>${d.missing ? d.missing + ' without a score' : 'everyone scored'}</div></div>
<div class='card kpi'><div class='sub'>Pass rate</div><div class='big'>${d.pass_rate == null ? '—' : d.pass_rate + '%'}</div><div class='sub'>E or better</div></div>
<div class='card kpi'><div class='sub'>Grades</div><div class='udist'>${grades.map(g => `<span title='${g}: ${dist[g] || 0}'><i style='height:${Math.round(100 * (dist[g] || 0) / most)}%'></i><b>${g}</b></span>`).join('')}</div></div></div>
${d.history.length && d.history[d.history.length - 1].action === 'return' ? `<div class='card ureg-bad'><b>Sent back by ${E(d.history[d.history.length - 1].by)}</b><span class='sub'>${E(d.history[d.history.length - 1].note)}</span></div>` : ''}
<div class='card'><form data-usave='${c.id}'><table class='tb sres-t'><thead><tr><th>Matric no.</th><th>Student</th><th class='nr'>CA /${d.ca_max}</th><th class='nr'>Exam /${d.exam_max}</th><th class='nr'>Total</th><th>Grade</th>${d.space_tests && d.space_tests.length ? `<th class='nr' title='Average on the course space tests'>Tests</th>` : ''}<th class='nr'>Attendance</th></tr></thead><tbody>${d.rows.map(r => `<tr><td>${E(r.matric)}</td><td><b>${E(r.name)}</b>${r.carryover ? ' ' + pill('Carryover', 'n') : ''}</td><td class='nr'><input type='number' step='0.5' min='0' max='${d.ca_max}' name='ca-${r.id}' value='${r.ca ?? ''}' ${d.can_edit ? '' : 'disabled'} aria-label='CA for ${E(r.name)}'></td><td class='nr'><input type='number' step='0.5' min='0' max='${d.exam_max}' name='exam-${r.id}' value='${r.exam ?? ''}' ${d.can_edit ? '' : 'disabled'} aria-label='Exam for ${E(r.name)}'></td><td class='nr'><b>${r.total ?? ''}</b></td><td>${r.grade ? pill(r.grade, r.point > 0 ? (r.point >= 4 ? 'ok' : 'n') : 'bad') : ''}</td>${d.space_tests && d.space_tests.length ? `<td class='nr'>${r.tests == null ? `<span class='sub'>—</span>` : r.tests + '%'}</td>` : ''}<td class='nr'>${r.attendance == null ? `<span class='sub'>—</span>` : pill(r.attendance + '%', r.eligible ? 'n' : 'bad')}</td></tr>`).join('') || `<tr><td colspan='8'>${empty('No approved registrations for this course yet.')}</td></tr>`}</tbody></table>
<div class='sform-foot'>${d.can_edit && d.rows.length ? `<button class='btn' type='submit'>Save scores</button>` : ''}${d.can_edit && d.rows.length && d.space_tests && d.space_tests.length ? `<button class='btn' type='button' data-cafill='${c.id}'>Fill CA from tests</button>` : ''}${d.can_submit ? `<button class='btn p' type='button' data-uact='${c.id}:submit'>Submit to HoD</button>` : ''}${d.can_approve ? `<button class='btn p' type='button' data-uact='${c.id}:approve'>Approve as ${E(d.approves_as)}</button>` : ''}${d.can_return ? `<button class='btn' type='button' data-uact='${c.id}:return'>Send back to lecturer</button>` : ''}${d.can_edit ? `<span class='sub'>Students below ${d.min_attendance}% attendance are marked red. Enter 0 for a student who sat the exam and scored nothing.</span>` : ''}</div></form></div>
${d.history.length ? `<div class='card'><b>History</b><ul class='uhist'>${d.history.slice().reverse().map(h => `<li><b>${E(h.by)}</b> ${E({ submit: 'submitted the scores', approve: 'approved', return: 'sent it back' }[h.action] || h.action)} <span class='sub'>${fmtWhen(h.at)}</span>${h.note ? `<div class='sub'>“${E(h.note)}”</div>` : ''}</li>`).join('')}</ul></div>` : ''}`;
}

function summaryView() {
    const dir = load('dir', '/api/school/directory', 'sres');
    if (!dir) return loading('', '');
    const groups = (dir.classes || []).filter(k => k.department);
    if (!groups.length) return `<div class='card'>${empty('Level groups appear once students have a department and level.')}</div>`;
    const k = TAB.urk || groups[0].id;
    const pick = `<div class='sbar'><select class='ssearch' data-urk aria-label='Level group'>${groups.map(g => `<option value='${g.id}'${g.id === k ? ' selected' : ''}>${E(g.name)}</option>`).join('')}</select><button class='btn noprint' data-print>Print</button></div>`;
    const s = load('usum:' + k, '/api/school/uni/summary/' + k, 'sres');
    if (!s) return pick + loading('', '');
    if (s.error) return pick + empty(s.error);
    return pick + `<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${E(s.department)} · ${E(s.level)} level</b><div class='sub'>${E(s.term)} · ${s.all_released ? 'all results released' : 'includes results still being approved'}</div></div><span class='sub'>Average GPA <b>${gp(s.average_gpa)}</b> · ${plural(s.probation, 'student')} on probation</span></div>
<div class='uq-c'>${s.courses.map(c => pill(`${c.code} · ${c.stage_label}`, stageTone(c.stage))).join('') || `<span class='sub'>No scores entered yet this semester.</span>`}</div></div>
<div class='card stable'><table class='tb'><thead><tr><th>Matric no.</th><th>Name</th><th class='nr'>Units</th><th class='nr'>Points</th><th class='nr'>GPA</th><th class='nr'>CGPA</th><th>Outstanding</th><th>Remark</th></tr></thead><tbody>${s.rows.map(r => `<tr><td>${E(r.matric)}</td><td><b>${E(r.name)}</b></td><td class='nr'>${r.tcu}</td><td class='nr'>${r.tcp}</td><td class='nr'><b>${gp(r.gpa)}</b></td><td class='nr'>${gp(r.cgpa)}</td><td>${r.outstanding.map(E).join(', ') || `<span class='sub'>None</span>`}</td><td>${pill(r.remark, r.remark === 'Pass' ? 'ok' : r.remark === 'Probation' ? 'bad' : r.remark === 'No results' ? 'n' : 'wait')}</td></tr>`).join('') || `<tr><td colspan='8'>${empty('No students in this group.')}</td></tr>`}</tbody></table></div>`;
}

function transcriptsView() {
    const dir = load('dir', '/api/school/directory', 'sres');
    if (!dir) return loading('', '');
    const q = (TAB.urq || '').toLowerCase();
    const list = (dir.students || []).filter(s => !q || (s.name + ' ' + s.class_name).toLowerCase().includes(q)).slice(0, 60);
    return `<div class='sbar'><span class='sub'>Open a student's statement of result. Official copies show Senate-approved results only.</span><input class='ssearch' type='search' placeholder='Search students' value='${E(TAB.urq || '')}' data-urq aria-label='Search students'></div>
<div class='card stable'><table class='tb'><tbody>${list.map(s => `<tr class='uclick' data-utrans='${s.id}' tabindex='0'><td><b>${E(s.name)}</b></td><td>${E(s.class_name)}</td><td class='ar'>${icon('right', 16)}</td></tr>`).join('') || `<tr><td>${empty('No students match.')}</td></tr>`}</tbody></table></div>`;
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-uopen]')) { TAB.ucourse = x.dataset.uopen; redrawSchool('sres'); scrollTo(0, 0); return; }
    if (t.closest('[data-uback]')) { TAB.ucourse = ''; drop('uboard'); redrawSchool('sres'); return; }
    if (x = t.closest('[data-urf]')) { TAB.urf = x.dataset.urf; redrawSchool('sres'); return; }
    if (x = t.closest('[data-uact]')) {
        const [id, action] = x.dataset.uact.split(':');
        let note = '';
        if (action === 'return') {
            note = (prompt('What needs changing? The lecturer will see this.') || '').trim();
            if (!note) return;
        } else if (action === 'submit' && !confirm('Submit these scores to the Head of Department? You cannot change them after this unless the sheet is sent back.')) return;
        else if (action === 'approve' && !confirm('Approve this result sheet?')) return;
        const d = await attempt(() => api.post(`/api/school/uni/results/${id}/${action}`, { note }),
            { success: { submit: 'Submitted to the HoD', approve: 'Approved', return: 'Sent back to the lecturer' }[action] });
        if (d) { SC['usheet:' + id] = d; drop('uboard', 'overview'); redrawSchool('sres'); }
    }
});

document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.matches('tr[data-uopen], tr[data-utrans]')) e.target.click();
});

document.addEventListener('change', e => {
    if (e.target.matches('[data-urk]')) { TAB.urk = e.target.value; redrawSchool('sres'); }
});

document.addEventListener('input', e => {
    if (!e.target.matches('[data-urq]')) return;
    TAB.urq = e.target.value;
    clearTimeout(e.target._t);
    e.target._t = setTimeout(() => { redrawSchool('sres'); const s = $('[data-urq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-usave]');
    if (!f) return;
    e.preventDefault();
    const id = f.dataset.usave, v = formValues(f), sheet = SC['usheet:' + id];
    const rows = sheet.rows.map(r => ({ id: r.id, ca: v['ca-' + r.id], exam: v['exam-' + r.id] }));
    const d = await attempt(() => api.post('/api/school/uni/results/' + id, { rows }), { success: 'Scores saved' });
    if (d) { SC['usheet:' + id] = d; drop('uboard'); redrawSchool('sres'); }
});
