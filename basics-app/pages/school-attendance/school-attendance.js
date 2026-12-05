// ======================================================================
// school-attendance.js
// Class registers: pick a class and a day, mark each student, save. Parents
// of absent children are told automatically (school setting). The summary
// shows each student's attendance over the last 30 days.
// ======================================================================

pages.satt = () => {
    if (UNI()) return uniAttendance();
    const dir = load('dir', '/api/school/directory', 'satt');
    const head = pageHeader('Attendance', 'Mark the register. Parents of absent children get a message.');
    if (!dir) return loading('Attendance');
    if (dir.error) return failed('Attendance', dir);
    if (!dir.classes.length) return head + `<div class='card'>${empty('No classes yet. Create classes on the Students page first.')}</div>`;
    const k = TAB.attk || dir.classes[0].id, day = TAB.attd || today(), view = TAB.attv || 'register';
    const bar = `<div class='sbar'><div class='row' style='gap:8px;flex-wrap:wrap'><select class='ssearch' data-attk aria-label='Class'>${dir.classes.map(c => `<option value='${c.id}'${c.id === k ? ' selected' : ''}>${E(c.name)}</option>`).join('')}</select>${view === 'register' ? `<input class='ssearch' type='date' value='${day}' max='${today()}' data-attd aria-label='Day'>` : ''}</div>${tabsBar('attv', [['register', 'Register'], ['summary', 'Last 30 days']], view)}</div>`;
    if (view === 'summary') {
        const s = load('attsum:' + k, `/api/school/attendance/${k}`, 'satt');
        if (!s) return head + bar + loading('', '');
        if (s.error) return head + bar + empty(s.error);
        return head + bar + `<div class='card stable'><table class='tb'><thead><tr><th>Student</th><th class='nr'>Days marked</th><th class='nr'>Present</th><th class='nr'>Late</th><th class='nr'>Absent</th><th class='nr'>Rate</th></tr></thead><tbody>${s.students.map(x => `<tr><td><b>${E(x.name)}</b></td><td class='nr'>${x.days}</td><td class='nr'>${x.present}</td><td class='nr'>${x.late}</td><td class='nr'>${x.absent}</td><td class='nr'>${x.rate == null ? '—' : pill(x.rate + '%', x.rate < 80 ? 'bad' : x.rate < 90 ? 'wait' : 'ok')}</td></tr>`).join('')}</tbody></table></div>`;
    }
    const r = load(`att:${k}:${day}`, `/api/school/attendance/${k}/${day}`, 'satt');
    if (!r) return head + bar + loading('', '');
    if (r.error) return head + bar + empty(r.error);
    const edit = can('attendance', 'edit');
    const counts = s => r.students.filter(x => (TAB.attm || {})[x.id] === s || (!(x.id in (TAB.attm || {})) && x.status === s)).length;
    const marks = TAB.attm || {};
    return head + bar + `<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${E(r.class.name)}</b> · ${new Date(day + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })} ${r.marked ? pill('Marked', 'ok') : pill('Not marked yet', 'wait')}<div class='sub'>${counts('present')} present · ${counts('late')} late · ${counts('absent')} absent · ${counts('excused')} excused</div></div>${edit ? `<button class='btn' data-attall>Mark everyone present</button>` : ''}</div>
<div class='sreg'>${r.students.map(x => { const v = marks[x.id] || x.status; return `<div class='sreg-r'><span><b>${E(x.name)}</b> <span class='sub'>${E(x.matric)}</span></span><span class='sreg-b' role='radiogroup' aria-label='${E(x.name)}'>${['present', 'late', 'absent', 'excused'].map(s => `<button class='a-${s}${v === s ? ' on' : ''}' role='radio' aria-checked='${v === s}' ${edit ? `data-attm='${x.id}:${s}'` : 'disabled'}>${s[0].toUpperCase() + s.slice(1)}</button>`).join('')}</span></div>`; }).join('') || empty('No students in this class.')}</div>
${edit && r.students.length ? `<div class='sform-foot'><button class='btn p' data-attsave>Save register</button>${Object.keys(marks).length ? `<span class='sub'>${Object.keys(marks).length} changes not saved yet</span>` : ''}</div>` : ''}</div>`;
};

document.addEventListener('change', e => {
    if (e.target.matches('[data-attk]')) { TAB.attk = e.target.value; TAB.attm = {}; redrawSchool('satt'); }
    if (e.target.matches('[data-attd]')) { TAB.attd = e.target.value; TAB.attm = {}; redrawSchool('satt'); }
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-attm]')) {
        const [id, s] = x.dataset.attm.split(':');
        TAB.attm = { ...(TAB.attm || {}), [id]: s };
        return redrawSchool('satt');
    }
    if (t.closest('[data-attall]')) {
        const k = TAB.attk || SC.dir.classes[0].id, day = TAB.attd || today(), r = SC[`att:${k}:${day}`];
        TAB.attm = Object.fromEntries(r.students.map(s => [s.id, 'present']));
        return redrawSchool('satt');
    }
    if (t.closest('[data-attsave]')) {
        const k = TAB.attk || SC.dir.classes[0].id, day = TAB.attd || today(), r = SC[`att:${k}:${day}`];
        const marks = Object.fromEntries(r.students.map(s => [s.id, (TAB.attm || {})[s.id] || s.status]).filter(([, v]) => v));
        const out = await attempt(() => api.post(`/api/school/attendance/${k}/${day}`, { marks }), { success: 'Register saved' });
        if (out) { SC[`att:${k}:${day}`] = out; TAB.attm = {}; drop('attsum:' + k, 'overview'); redrawSchool('satt'); }
    }
});
