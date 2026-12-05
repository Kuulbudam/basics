// ======================================================================
// school-lectures.js  (universities; the Attendance page calls uniAttendance())
// Lecture registers per course: pick a course and a day, mark each
// registered student. Each student's attendance rate so far is shown with
// exam eligibility (75% unless the university set another figure).
// ======================================================================

function uniAttendance() {
    const head = pageHeader('Lecture attendance', 'Mark who came to each lecture. Students below the minimum may not sit the exam.');
    const list = load('ulect', '/api/school/uni/lectures', 'satt');
    if (!list) return head + loading('', '');
    if (list.error) return head + `<div class='card'>${empty(list.error)}</div>`;
    if (!list.length) return head + `<div class='card'>${empty('No courses to take registers for this semester. Courses assigned to you on the Courses page appear here.')}</div>`;
    const c = TAB.ulc && list.find(x => x.id === TAB.ulc) ? TAB.ulc : (list.find(x => x.mine) || list[0]).id, day = TAB.uld || today();
    const bar = `<div class='sbar'><div class='row' style='gap:8px;flex-wrap:wrap'><select class='ssearch' data-ulc aria-label='Course'>${list.map(x => `<option value='${x.id}'${x.id === c ? ' selected' : ''}>${E(x.code)} · ${E(x.title)}${x.mine ? ' (yours)' : ''}</option>`).join('')}</select><input class='ssearch' type='date' value='${day}' max='${today()}' data-uld aria-label='Day'></div></div>`;
    const r = load(`ulreg:${c}:${day}`, `/api/school/uni/lectures/${c}/${day}`, 'satt');
    if (!r) return head + bar + loading('', '');
    if (r.error) return head + bar + `<div class='card'>${empty(r.error)}</div>`;
    const marks = TAB.ulm || {}, v = x => marks[x.id] || x.status;
    const n = s => r.students.filter(x => v(x) === s).length;
    const below = r.students.filter(x => !x.eligible).length;
    return head + bar + `<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${E(r.course.code)}</b> · ${new Date(day + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })} ${r.marked ? pill('Marked', 'ok') : pill('Not marked yet', 'wait')}<div class='sub'>${n('present')} present · ${n('late')} late · ${n('absent')} absent · ${n('excused')} excused${below ? ` · <b>${below}</b> below ${r.min_attendance}%` : ''}</div></div>${r.can_mark && r.students.length ? `<button class='btn' data-ulall='${c}:${day}'>Mark everyone present</button>` : ''}</div>
<div class='sreg'>${r.students.map(x => `<div class='sreg-r'><span><b>${E(x.name)}</b> <span class='sub'>${E(x.matric)}</span> ${x.rate == null ? '' : pill(x.rate + '%', x.eligible ? 'n' : 'bad')}</span><span class='sreg-b' role='radiogroup' aria-label='${E(x.name)}'>${['present', 'late', 'absent', 'excused'].map(s => `<button class='a-${s}${v(x) === s ? ' on' : ''}' role='radio' aria-checked='${v(x) === s}' ${r.can_mark ? `data-ulm='${x.id}:${s}'` : 'disabled'}>${s[0].toUpperCase() + s.slice(1)}</button>`).join('')}</span></div>`).join('') || empty('No student has an approved registration for this course yet.')}</div>
${r.can_mark && r.students.length ? `<div class='sform-foot'><button class='btn p' data-ulsave='${c}:${day}'>Save register</button>${Object.keys(marks).length ? `<span class='sub'>${plural(Object.keys(marks).length, 'change')} not saved yet</span>` : ''}</div>` : ''}</div>`;
}

document.addEventListener('change', e => {
    if (e.target.matches('[data-ulc]')) { TAB.ulc = e.target.value; TAB.ulm = {}; redrawSchool('satt'); }
    if (e.target.matches('[data-uld]')) { TAB.uld = e.target.value; TAB.ulm = {}; redrawSchool('satt'); }
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-ulm]')) {
        const [id, s] = x.dataset.ulm.split(':');
        TAB.ulm = { ...(TAB.ulm || {}), [id]: s };
        redrawSchool('satt');
        return;
    }
    if (x = t.closest('[data-ulall]')) {
        const r = SC['ulreg:' + x.dataset.ulall] || { students: [] };
        TAB.ulm = { ...(TAB.ulm || {}), ...Object.fromEntries(r.students.map(s => [s.id, 'present'])) };
        redrawSchool('satt');
        return;
    }
    if (x = t.closest('[data-ulsave]')) {
        const [c, day] = x.dataset.ulsave.split(':');
        const r = await attempt(() => api.post(`/api/school/uni/lectures/${c}/${day}`, { marks: TAB.ulm || {} }), { success: 'Register saved' });
        if (r) { SC[`ulreg:${c}:${day}`] = r; TAB.ulm = {}; redrawSchool('satt'); }
    }
});
