// ======================================================================
// school-staff.js
// Staff directory: create office and teaching staff accounts, their profile,
// roles (with an optional class or section scope), salary set-up for payroll,
// and switching an account off when someone leaves.
// ======================================================================

pages.sstaff = () => {
    const list = load('staff', '/api/school/staff', 'sstaff');
    const roles = load('roles', '/api/school/roles', 'sstaff');
    const head = pageHeader('Staff', `Everyone who works at the ${W('school')}: their account, roles and records. Open someone to change their roles, reset their password or switch their account off.`,
        (ME.role === 'admin' ? `<button class='btn' data-stest>Test accounts</button> ` : '') + (can('people', 'edit') ? `<button class='btn p' data-snew>${icon('plus', 16)} Add staff</button>` : ''));
    if (!list || !roles) return loading('Staff');
    if (list.error) return failed('Staff', list);
    const teach = UNI() ? 'Lecturers' : 'Teachers';
    const kind = TAB.staffk || '', q = (TAB.staffq || '').toLowerCase();
    const kinds = [['', 'Everyone', list.length], ['instructor', teach, list.filter(s => s.account === 'instructor').length],
        ['staff', 'Office staff', list.filter(s => s.account === 'staff').length], ['admin', 'Administrators', list.filter(s => s.account === 'admin').length],
        ['none', 'No role yet', list.filter(s => s.account !== 'admin' && !s.roles.length).length]].filter((k, i) => i === 0 || k[2]);
    const shown = list.filter(s => (!kind || (kind === 'none' ? s.account !== 'admin' && !s.roles.length : s.account === kind))
        && (!q || (s.name + ' ' + s.email + ' ' + s.job_title + ' ' + s.department + ' ' + s.roles.map(r => r.name).join(' ')).toLowerCase().includes(q)));
    const acct = s => s.account === 'instructor' ? (UNI() ? 'Lecturer' : 'Teacher') : s.account === 'admin' ? 'Administrator' : 'Office staff';
    return head + `<div class='sbar stf-bar'><div class='chips stf-k' role='tablist' aria-label='Filter staff'>${kinds.map(([k, l, n]) => `<button role='tab' aria-selected='${kind === k}' class='${kind === k ? 'on' : ''}' data-staffk='${k}'>${l} <span class='sub'>${n}</span></button>`).join('')}</div>
<input class='ssearch' type='search' placeholder='Search name, email, job or role' value='${E(TAB.staffq || '')}' data-staffq aria-label='Search staff'></div>
<div class='card stable'>${shown.length ? `<table class='tb stf-t'><thead><tr><th>Name</th><th>Job</th><th>Roles</th><th>Last sign-in</th><th></th></tr></thead><tbody>${shown.map(s => `<tr class='sclick${s.status !== 'Active' ? ' stud-off' : ''}' data-sopen='${s.id}' tabindex='0'><td><span class='stf-n'><span class='sst-av'>${E(initialsOf(s.name))}</span><span><b>${E(s.name)}</b>${s.status !== 'Active' ? ' ' + pill('Switched off', 'bad') : ''}<span class='sub'>${E(s.email)}</span></span></span></td><td>${E(s.job_title || acct(s))}${(s.job_title && s.job_title !== acct(s)) || s.department ? `<div class='sub'>${E([s.job_title && s.job_title !== acct(s) ? acct(s) : '', s.department].filter(Boolean).join(' · '))}</div>` : ''}</td><td><span class='stf-r'>${s.account === 'admin' ? pill('Full access', 'n') : s.roles.length ? s.roles.map(r => pill(r.name + (r.scope ? ' · ' + scopeLabel(r.scope) : ''), 'n')).join('') : `<span class='sub'>No role yet</span>`}</span></td><td>${s.last_login_at ? fmtDay(s.last_login_at) : `<span class='sub'>Not yet</span>`}</td><td class='ar'>${icon('right', 16)}</td></tr>`).join('')}</tbody></table>`
        : empty(list.length ? 'No staff match.' : 'No staff yet. Add your first staff member.')}</div>`;
};

const scopeLabel = s => {
    if (!s) return '';
    const [k, v] = s.split(':');
    if (k === 'section' || k === 'faculty' || k === 'department') return v;
    const c = ((SC.dir || {}).classes || []).find(x => x.id === v);
    return c ? c.name : 'one class';
};

function staffForm(s) {
    const roles = SC.roles || [], dir = SC.dir || {}, mine = s ? s.roles : [], pay = !s || 'basic_salary' in s;
    const sections = [...new Set((dir.classes || []).map(c => c.section).filter(Boolean))];
    const scopeOpts = r => UNI() ? `<select name='scope-${r.id}' aria-label='Where ${E(r.name)} applies'><option value=''>Whole university</option>${(dir.faculties || []).length ? `<optgroup label='Faculty'>${dir.faculties.map(x => `<option value='faculty:${E(x)}'${r.scope === 'faculty:' + x ? ' selected' : ''}>${E(x)}</option>`).join('')}</optgroup>` : ''}${(dir.departments || []).length ? `<optgroup label='Department'>${dir.departments.map(x => `<option value='department:${E(x.name)}'${r.scope === 'department:' + x.name ? ' selected' : ''}>${E(x.name)}</option>`).join('')}</optgroup>` : ''}${(dir.classes || []).length ? `<optgroup label='Level group'>${dir.classes.map(c => `<option value='class:${c.id}'${r.scope === 'class:' + c.id ? ' selected' : ''}>${E(c.name)} only</option>`).join('')}</optgroup>` : ''}</select>`
        : `<select name='scope-${r.id}' aria-label='Where ${E(r.name)} applies'><option value=''>Whole school</option>${sections.map(x => `<option value='section:${E(x)}'${r.scope === 'section:' + x ? ' selected' : ''}>${E(x)} section</option>`).join('')}${(dir.classes || []).map(c => `<option value='class:${c.id}'${r.scope === 'class:' + c.id ? ' selected' : ''}>${E(c.name)} only</option>`).join('')}</select>`;
    const line = (l, kind) => `<div class='sal-l'><input name='${kind}-label' placeholder='${kind === 'allow' ? 'Transport' : 'Pension'}' value='${E(l ? l.label : '')}' aria-label='Label'><input name='${kind}-amount' type='number' step='any' placeholder='Amount ₦' value='${l && l.amount != null ? l.amount : ''}' aria-label='Amount'><input name='${kind}-percent' type='number' step='any' placeholder='or % of basic' value='${l && l.percent != null ? l.percent : ''}' aria-label='Percent of basic salary'></div>`;
    const f = (k, l, t = 'text', opts) => fieldHtml({ key: k, label: l, type: t, options: opts || [] }, s ? s[k] : '');
    return `<h2>${s ? E(s.name) : 'Add a staff member'}</h2>${s ? `<p class='sub'>${E(s.email)} · ${s.account === 'instructor' ? (UNI() ? 'Lecturer account' : 'Teaching account') : s.account === 'admin' ? 'Administrator' : 'Office account'}${s.last_login_at ? ' · last signed in ' + fmtDay(s.last_login_at) : ' · has not signed in yet'}</p>` : `<p class='sub'>They get an email with a temporary password and choose their own when they first sign in.</p>`}
<form class='sform' data-ssave='${s ? s.id : ''}'><div class='sgrid'>
${s ? '' : `${fieldHtml({ key: 'name', label: 'Full name', required: true })}${fieldHtml({ key: 'email', label: 'Email', required: true })}<label class='fl'>Account<select name='account'><option value='staff'>Office staff</option><option value='instructor'>${UNI() ? 'Lecturer (teaching account)' : 'Teacher (also teaches classes)'}</option></select></label>`}
${f('job_title', 'Job title')}${f('department', 'Department')}${f('staff_no', 'Staff number')}${f('phone', 'Phone')}${f('employment_type', 'Employment', 'select', ['Full-time', 'Part-time', 'Contract', 'Volunteer'])}${f('date_employed', 'Date employed', 'date')}${f('next_of_kin', 'Next of kin')}
</div>
${s && s.account === 'admin' ? '' : can('people', 'approve') ? `<h3 class='sfh'>Roles</h3><p class='sub'>Tick each role this person holds. ${UNI() ? 'A role can cover the whole university, one faculty (a Dean), one department (a HoD) or one level group (a level adviser).' : 'A role can apply to the whole school, one section or one class.'}</p><div class='srolepick'>${roles.map(r => { const has = mine.find(m => m.id === r.id); return `<label class='srp'><input type='checkbox' name='role-${r.id}' ${has ? 'checked' : ''}><span><b>${E(r.name)}</b><span class='sub'>${Object.keys(r.permissions).length} modules</span></span>${scopeOpts(has || { id: r.id, scope: '' })}</label>`; }).join('') || `<p class='sub'>No roles yet. Create them on the Roles page.</p>`}</div>` : ''}
${pay && (can('payroll', 'edit') || can('hr', 'edit')) ? `<h3 class='sfh'>Pay</h3><div class='sgrid'>${f('basic_salary', 'Basic monthly salary (₦)', 'number')}${(SC.banks || []).length ? `<label class='fl'><span class='fl-l'>Bank</span><select name='bank_name'><option value=''>Choose the bank</option>${[...new Set([...(s && s.bank_name && !SC.banks.some(b => b.name === s.bank_name) ? [s.bank_name] : []), ...SC.banks.map(b => b.name)])].map(n => `<option${s && s.bank_name === n ? ' selected' : ''}>${E(n)}</option>`).join('')}</select></label>` : f('bank_name', 'Bank')}${f('bank_account', 'Account number')}</div>
<div class='sal'><b class='sub'>Allowances</b>${[...(s && s.allowances || []), null, null].slice(0, Math.max(2, (s && s.allowances || []).length + 1)).map(l => line(l, 'allow')).join('')}<b class='sub'>Deductions</b>${[...(s && s.deductions || []), null, null].slice(0, Math.max(2, (s && s.deductions || []).length + 1)).map(l => line(l, 'deduct')).join('')}</div>` : ''}
<div class='sform-foot'><button class='btn p' type='submit'>${s ? 'Save changes' : 'Create account'}</button>${s && s.id !== ME.id && can('people', 'edit') && s.account !== 'admin' ? `<button class='btn danger' type='button' data-sstatus='${s.id}:${s.status === 'Active' ? 'Disabled' : 'Active'}'>${s.status === 'Active' ? 'Switch off account' : 'Switch account back on'}</button>` : ''}${s && s.id !== ME.id && (s.account === 'admin' ? ME.role === 'admin' : can('people', 'edit')) ? `<button class='btn' type='button' data-pwreset='${s.id}' data-who='${E(s.name)}'>Reset password</button>` : ''}</div></form>`;
}

function staffBody(form) {
    const v = formValues(form), body = {};
    ['name', 'email', 'account', 'job_title', 'department', 'staff_no', 'phone', 'employment_type', 'date_employed', 'next_of_kin', 'basic_salary', 'bank_name', 'bank_account']
        .forEach(k => { if (k in v) body[k] = v[k]; });
    if (form.querySelector("[name^='role-']"))
        body.roles = (SC.roles || []).filter(r => v['role-' + r.id]).map(r => ({ id: r.id, scope: v['scope-' + r.id] || '' }));
    const lines = kind => [...form.querySelectorAll(`[name='${kind}-label']`)].map((el, i) => ({
        label: el.value, amount: form.querySelectorAll(`[name='${kind}-amount']`)[i].value, percent: form.querySelectorAll(`[name='${kind}-percent']`)[i].value
    })).filter(l => l.label.trim()).map(l => l.percent !== '' ? { label: l.label, percent: l.percent } : { label: l.label, amount: l.amount || 0 });
    if (form.querySelector("[name='allow-label']")) {
        body.allowances = lines('allow');
        body.deductions = lines('deduct');
    }
    return body;
}

function shownPassword(r, who) {
    if (r.emailed) return toast(`Account created. ${who} has been emailed their sign-in details.`);
    openModal(`<h2>Account created</h2><p>Email isn't set up on the server, so share this temporary password with ${E(who)} yourself. They will choose a new one when they sign in.</p><p class='stemp'>${E(r.temporary_password)}</p><div class='sform-foot'><button class='btn p' data-mclose>Done</button></div>`);
}

// Test accounts: one staff account per role (plus a teacher) on the admin's
// own email with +test-<role>, one shared password, for trying every role out.
function testAccountsModal(d, password) {
    const rows = d.accounts.map(a => `<tr><td><b>${E(a.role)}</b></td><td class='sub'>${E(a.email)}</td></tr>`).join('');
    return `<h2>Test accounts</h2><p class='sub'>One account for every role, plus a teacher, so you can sign in as each and see what they can do. They use your own email with <b>+test-…</b>, so any sign-in codes come to your inbox. No welcome emails are sent.</p>
${password ? `<p>Password for all of them:</p><p class='stemp'>${E(password)}</p><p class='sub'>Copy it now: it is only shown once. Use a private window to stay signed in as yourself.</p>` : ''}
${d.accounts.length ? `<div class='card stable' style='margin:12px 0'><table class='tb'><thead><tr><th>Role</th><th>Sign in with</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<p class='sub'>There are no test accounts right now.</p>`}
<div class='sform-foot'><button class='btn p' data-stestmake>${d.accounts.length ? 'Make again with a new password' : 'Create test accounts'}</button>${d.accounts.length ? `<button class='btn' data-stestcopy>Copy list</button><button class='btn danger' data-stestdel>Remove all test accounts</button>` : ''}</div>`;
}
let lastTestAccounts = null;

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-stest]')) {
        const d = await attempt(() => api.get('/api/school/test-accounts'));
        if (d) { lastTestAccounts = { ...d, password: '' }; openModal(testAccountsModal(d), true); }
        return;
    }
    if (t.closest('[data-stestmake]')) {
        const d = await attempt(() => api.post('/api/school/test-accounts', {}));
        if (d) { lastTestAccounts = d; openModal(testAccountsModal(d, d.password), true); drop('staff'); redrawSchool('sstaff'); }
        return;
    }
    if (t.closest('[data-stestcopy]') && lastTestAccounts) {
        const text = lastTestAccounts.accounts.map(a => `${a.role}: ${a.email}`).join('\n') + (lastTestAccounts.password ? `\nPassword: ${lastTestAccounts.password}` : '');
        (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(() => toast('List copied'), () => toast('Copy is blocked here'));
        return;
    }
    if (t.closest('[data-stestdel]')) {
        if (!confirm('Remove every test account? Anything they recorded stays; those accounts are switched off instead of deleted.')) return;
        const r = await attempt(() => api.del('/api/school/test-accounts'));
        if (r) { closeModal(); toast(`${plural(r.deleted, 'test account')} removed${r.disabled ? `, ${r.disabled} switched off` : ''}.`); drop('staff'); redrawSchool('sstaff'); }
        return;
    }
    if (t.closest('[data-snew]') || (x = t.closest('[data-sopen]'))) {
        if (!SC.dir) SC.dir = await attempt(() => api.get('/api/school/directory')) || {};
        if (!SC.banks && can('payroll', 'edit')) SC.banks = await api.get('/api/school/banks').catch(() => []) || [];
        if (!SC.roles) SC.roles = await attempt(() => api.get('/api/school/roles')) || [];
        openModal(staffForm(x ? (SC.staff || []).find(s => s.id === x.dataset.sopen) : null), true);
        return;
    }
    if (x = t.closest('[data-sstatus]')) {
        const [id, status] = x.dataset.sstatus.split(':');
        if (status === 'Disabled' && !confirm('Switch this account off? They will not be able to sign in. Their records stay.')) return;
        if (await attempt(() => api.put('/api/school/staff/' + id, { status }), { success: status === 'Active' ? 'Account switched back on' : 'Account switched off' })) {
            closeModal();
            drop('staff');
            redrawSchool('sstaff');
        }
    }
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-ssave]');
    if (!f) return;
    e.preventDefault();
    const id = f.dataset.ssave, body = staffBody(f);
    const r = await attempt(() => id ? api.put('/api/school/staff/' + id, body) : api.post('/api/school/staff', body), { success: id ? 'Saved' : '' });
    if (!r) return;
    closeModal();
    if (!id) shownPassword(r, body.name);
    drop('staff', 'roles', 'dir');
    redrawSchool('sstaff');
});

document.addEventListener('input', e => {
    if (!e.target.matches('[data-staffq]')) return;
    TAB.staffq = e.target.value;
    clearTimeout(e.target._t);
    e.target._t = setTimeout(() => { redrawSchool('sstaff'); const s = $('[data-staffq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
});

document.addEventListener('click', e => {
    const x = e.target.closest('[data-staffk]');
    if (x) { TAB.staffk = x.dataset.staffk; redrawSchool('sstaff'); }
});
