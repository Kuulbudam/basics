// ======================================================================
// users.js
// Admin People: students (search, add, enable/disable, CSV import/export)
// and staff. New accounts get a temporary password that is shown once.
// ======================================================================

const userFilters = {
    q: '', l: 'All', d: 'All', s: 'All'
};

let usersShown = 10, showAddStudent = false, showCsvImport = false, csvPendingRows = [], lastCreated = [];

const filteredUsers = () => USERS.filter(u => (userFilters.l === 'All' || u.l === userFilters.l) && (userFilters.d === 'All' || u.d === userFilters.d) && (userFilters.s === 'All' || u.s === userFilters.s) && (u.n + u.e + u.m).toLowerCase().includes(userFilters.q.toLowerCase()));

const userRows = () => {
    const r = filteredUsers();
    return `<p class='sub'>Showing ${Math.min(r.length, usersShown)} of ${r.length} students</p>` + (r.length ? table(['Student', 'Level', 'Department', 'Matric no.', 'Status', ''], r.slice(0, usersShown).map(u => [`${E(u.n)}<div class='sub'>${E(u.e)}</div>`, E(u.l), E(u.d), E(u.m), statusChip(u.s), `<button class='btn' data-ut='${E(u.id)}:${u.s === 'Active' ? 'Disabled' : 'Active'}'>${u.s === 'Active' ? 'Disable' : 'Enable'}</button> <button class='btn' data-pwreset='${E(u.id)}' data-who='${E(u.n)}'>Reset password</button>`])) : `<p class='sub'>No students match these filters.</p>`) + (r.length > usersShown ? `<button class='btn' data-um style='margin-top:10px'>Show more</button>` : '');
};

const addPersonForm = () => `<div class='card'><b>Add a person</b><div class='row' style='margin-top:8px'><label class='fl'>Full name<input id='as_n' maxlength='80'></label><label class='fl'>Email<input id='as_e' type='email' maxlength='254'></label><label class='fl'>Account type<select class='ci' id='as_r'><option value='student'>Student</option><option value='instructor'>Instructor</option><option value='admin'>Admin</option></select></label><label class='fl'>Level (students)<select class='ci' id='as_l'>${LEVELS.map(x => `<option>${x}</option>`).join('')}</select></label><label class='fl'>Department<input id='as_d' list='dl' maxlength='80'><datalist id='dl'>${[...new Set(USERS.map(u => u.d))].map(d => `<option value='${E(d)}'>`).join('')}</datalist></label></div><button class='cta' data-us>Create account</button></div>`;

const csvImportCard = () => `<div class='card'><b>Import students from CSV</b><p class='sub'>Columns: name, email, level, department. A matric number column is optional and is generated if left out. Upload a file or paste the rows.</p><input type='file' accept='.csv,text/csv' id='csvf' aria-label='CSV file'><textarea class='ans' id='csvt' style='min-height:110px' aria-label='CSV data' placeholder='name,email,level,department'></textarea><div class='row' style='margin-top:10px'><button class='btn p' data-csvp>Import</button></div><div id='csvr'></div></div>`;

// Temporary passwords are shown once, right after an account is created.
const createdCard = () => lastCreated.length ? `<div class='alert' style='display:block'><b>Share these temporary passwords now. They will not be shown again.</b><div style='overflow-x:auto'>${table(['Name', 'Email', 'Temporary password'], lastCreated.map(x => [E(x.name), E(x.email), `<code>${E(x.password)}</code>`]))}</div><div class='row' style='margin-top:8px'><button class='btn' data-copycreds>Copy as CSV</button> <button class='btn' data-hidecreds>Done</button></div></div>` : '';

const staffCard = () => `<div class='card'><b>Instructors and admins</b>${STAFF.map(p => `<div class='li'><div><b>${E(p.name)}</b><div class='sub'>${E(p.email)} · ${p.role === 'admin' ? 'Admin' : 'Instructor'}</div></div>${statusChip(p.status)}${p.id === ME.id ? '' : `<button class='btn' data-ut='${E(p.id)}:${p.status === 'Active' ? 'Disabled' : 'Active'}'>${p.status === 'Active' ? 'Disable' : 'Enable'}</button> <button class='btn' data-pwreset='${E(p.id)}' data-who='${E(p.name)}'>Reset password</button>`}</div>`).join('') || `<p class='sub'>No staff yet.</p>`}</div>`;

pages.users = () => {
    const lic = (SCHOOL && SCHOOL.licence) || { used: USERS.length, limit: 0 }, pct = lic.limit ? Math.min(100, Math.round(lic.used / lic.limit * 100)) : 0;
    return pageHeader('People', 'Manage the students and staff of your school.', `<button class='btn' data-ux>Export CSV</button> <button class='btn' data-imp>Import CSV</button> <button class='cta' data-ua>Add a person</button>`) + `<div class='stack'>${createdCard()}${showAddStudent ? addPersonForm() : ''}${showCsvImport ? csvImportCard() : ''}<div class='two'><div class='card'><div class='row'><label class='fl'>Search<input data-uf='q' value='${E(userFilters.q)}' placeholder='Name, email or matric no.'></label>${selectField('Level', 'uf', 'l', ['All', ...LEVELS], userFilters)}${selectField('Department', 'uf', 'd', ['All', ...new Set(USERS.map(u => u.d))], userFilters)}${selectField('Status', 'uf', 's', ['All', 'Active', 'Disabled'], userFilters)}</div><div id='ur'>${userRows()}</div></div><div class='stack'><div class='card'><b>Licence capacity</b><div class='big'>${pct}%</div>${progressBar(pct)}<p class='sub'>${lic.used.toLocaleString()} of ${lic.limit.toLocaleString()} students</p></div>${staffCard()}</div></div></div>`;
};

document.addEventListener('input', e => {
    const t = e.target, d = t.dataset;
    if (d.uf === 'q') {
        userFilters.q = t.value;
        usersShown = 10;
        $('#ur').innerHTML = userRows();
    }
});

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (t.tagName === 'SELECT' && d.uf) {
        userFilters[d.uf] = t.value;
        usersShown = 10;
        $('#ur').innerHTML = userRows();
    }
    if (t.id === 'csvf' && t.files[0]) {
        const r = new FileReader();
        r.onload = () => {
            $('#csvt').value = r.result;
            toast('File loaded');
        };
        r.readAsText(t.files[0]);
    }
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'users')
        return;
    if (t.closest('[data-ua]')) {
        showAddStudent = !showAddStudent;
        rerenderPage('users', 'users');
    }
    if (t.closest('[data-imp]')) {
        showCsvImport = !showCsvImport;
        rerenderPage('users', 'users');
    }
    if (t.closest('[data-us]')) {
        const body = { name: $('#as_n').value.trim(), email: $('#as_e').value.trim(), role: $('#as_r').value, level: $('#as_l').value, department: $('#as_d').value.trim() };
        if (body.role !== 'student') {
            body.level = '';
        }
        const r = await attempt(() => api.post('/api/people', body), { success: 'Account created' });
        if (r) {
            lastCreated = [{ name: r.user.name, email: r.user.email, password: r.temporary_password }];
            showAddStudent = false;
            await refreshData();
        }
    }
    if (x = t.closest('[data-ut]')) {
        const [id, status] = x.dataset.ut.split(':');
        if (await attempt(() => api.post(`/api/people/${id}/status`, { status }), { success: status === 'Disabled' ? 'Account disabled' : 'Account enabled' }))
            await refreshData();
    }
    if (t.closest('[data-um]')) {
        usersShown += 10;
        $('#ur').innerHTML = userRows();
    }
    if (t.closest('[data-ux]'))
        copyCsvToClipboard([['name', 'email', 'level', 'department', 'matric', 'status'], ...filteredUsers().map(u => [u.n, u.e, u.l, u.d, u.m, u.s])]);
    if (t.closest('[data-copycreds]'))
        copyCsvToClipboard([['name', 'email', 'temporary_password'], ...lastCreated.map(x => [x.name, x.email, x.password])]);
    if (t.closest('[data-hidecreds]')) {
        lastCreated = [];
        rerenderPage('users', 'users');
    }
    if (t.closest('[data-csvp]')) {
        const text = $('#csvt').value;
        if (!text.trim()) {
            toast('Paste or load a CSV first');
            return;
        }
        const r = await attempt(() => api.post('/api/people/import', { csv: text }));
        if (r) {
            lastCreated = r.created.map(c => ({ name: c.name, email: c.email, password: c.temporary_password }));
            showCsvImport = false;
            await refreshData();
            if (r.skipped.length)
                toast(`${r.created.length} imported, ${r.skipped.length} skipped. ${r.skipped[0].name}: ${r.skipped[0].problem}`);
            else
                toast(`${r.created.length} students imported`);
        }
    }
});
