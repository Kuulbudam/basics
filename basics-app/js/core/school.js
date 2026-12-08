// ======================================================================
// school.js
// Shared pieces for the school-office pages (staff, admin, parents):
// the sidebar built from the person's permissions, page data loading,
// modals, a small form builder, money formatting and the generic pages for
// the records modules (admissions, leave, store, library, welfare...).
// Pages live in /pages/school-* and /pages/parent-*.
// ======================================================================

let ACCESS = { levels: {}, roles: [] }, RECORD_META = [];
const LEVEL = { none: 0, view: 1, edit: 2, approve: 3 };
const can = (module, level = 'view') => (LEVEL[ACCESS.levels[module]] || 0) >= LEVEL[level];

// ---------------------------------------------------------------- secondary school or university
// The server says which (bootstrap "institution"); W() gives the right word.
let INST = { kind: 'secondary', words: {} };
const UNI = () => INST.kind === 'university';
const WORD_DEFAULTS = { term: 'term', terms: 'terms', Term: 'Term', class: 'class', Class: 'Class', parent: 'parent',
    Parent: 'Parent', head: 'Principal', matric: 'Admission no.', school: 'school' };
const W = k => (INST.words || {})[k] || WORD_DEFAULTS[k] || k;
const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;

function applyInstitution(d) {
    INST = d.institution || { kind: 'secondary', words: {} };
    if (!ME) return;
    if (ME.role === 'student' && SCHOOL) {
        const base = BASE_NAV.student || (BASE_NAV.student = NAV_ITEMS.student.slice());
        const mine = UNI() ? [['Registration', 'ureg'], ['Results', 'umine']] : [['Results', 'mres']];
        NAV_ITEMS.student = [...base.slice(0, 2), ...mine, ['Fees', 'myfees'], ['Exam prep', 'prep'], ...base.slice(2)];
        ['myfees', 'prep', 'mres'].forEach(ensureView);
    }
    if (ME.role === 'parent') {
        const base = BASE_NAV.parent || (BASE_NAV.parent = NAV_ITEMS.parent.slice());
        NAV_ITEMS.parent = base.map(n => n[1] === 'pres' && UNI() ? ['Results', 'pres'] : n);
    }
    ROLE_LABELS.parent = 'Parent';
}

// ---------------------------------------------------------------- sidebar per person
// Office staff see only the modules their roles allow; teachers and admins get
// the school pages added to their own menu.
function schoolNav() {
    const items = [];
    if (can('reports') || ME.role === 'staff') items.push([UNI() ? 'University overview' : 'School overview', 'sdash']);
    if (can('people')) items.push(['Staff', 'sstaff']);
    if (can('people', 'approve')) items.push(['Roles', 'sroles']);
    const lecturer = UNI() && ME.role === 'instructor';
    if (can('students')) items.push(['Students', 'sstud']);
    if (UNI() && (can('courses') || lecturer)) items.push(['Course catalogue', 'scourse']);
    if (can('fees')) items.push(['Fees', 'sfees']);
    if (can('finance')) items.push(['Expenses', 'sfin']);
    if (can('payroll')) items.push(['Payroll', 'spay']);
    if (can('attendance') || lecturer) items.push([UNI() ? 'Lecture attendance' : 'Attendance', 'satt']);
    if (can('results') || lecturer) items.push(['Results', 'sres']);
    if (can('results', 'edit') || ME.role === 'instructor' || ME.role === 'admin') { items.push(['Question bank', 'qbank']); ensureView('qbank'); }
    if (RECORD_META.some(m => m.level !== 'none')) items.push([UNI() ? 'Office' : 'School office', 'shub']);
    if (can('communication', 'edit')) items.push([UNI() ? 'Notices' : 'School notices', 'sann']);
    if (can('audit')) items.push(['Audit log', 'saudit']);
    if (ME.role === 'admin') items.push([UNI() ? 'University settings' : 'School settings', 'sset']);
    items.push(['My requests', 'sme']);
    return items;
}

function applySchoolAccess(d) {
    applyInstitution(d);
    ACCESS = d.access || { levels: {}, roles: [] };
    RECORD_META = d.records || [];
    RECORD_META.forEach(m => ensureView('rec-' + m.key));
    if (ME.role === 'staff')
        NAV_ITEMS.staff = [...schoolNav(), ['Notifications', 'alerts'], ['Profile', 'profile']];
    else if (ME.role === 'admin' || ME.role === 'instructor') {
        let base = BASE_NAV[ME.role] || (BASE_NAV[ME.role] = NAV_ITEMS[ME.role].slice());
        // A school admin manages people on the Staff and Students pages, and a
        // university's courses live in the catalogue, so the plain LMS pages go.
        if (ME.role === 'admin') base = base.filter(n => n[1] !== 'users' && !(UNI() && n[1] === 'acourse'));
        const extra = schoolNav().filter(n => !base.some(b => b[1] === n[1]));
        const tail = base.filter(n => SECONDARY_NAV.includes(n[0]));
        NAV_ITEMS[ME.role] = [...base.filter(n => !SECONDARY_NAV.includes(n[0])), ...extra, ...tail];
    }
}
const BASE_NAV = {};

// A page's <main> is created on first use, so pages can be added without editing index.html.
function ensureView(name) {
    if (!document.getElementById('v-' + name)) {
        const m = document.createElement('main');
        m.className = 'view';
        m.id = 'v-' + name;
        $('#v-dash').parentNode.appendChild(m);
    }
}

// ---------------------------------------------------------------- data per page
// SC holds each page's data. load() asks the server once and redraws the page
// when the answer arrives; drop() forgets data so the next draw asks again.
const SC = {}, SC_LOADING = {};

function load(key, url, page) {
    if (key in SC)
        return SC[key];
    if (!SC_LOADING[key]) {
        SC_LOADING[key] = true;
        api.get(url).then(d => { SC[key] = d; }).catch(e => { SC[key] = { error: e.message }; })
            .finally(() => { delete SC_LOADING[key]; redrawSchool(page); });
    }
    return undefined;
}

function drop(...keys) {
    keys.forEach(k => Object.keys(SC).forEach(x => { if (x === k || x.startsWith(k + ':')) delete SC[x]; }));
}

function redrawSchool(page) {
    if (page && currentPage === page && pages[page]) {
        const y = scrollY;
        $('#v-' + page).innerHTML = pages[page]();
        scrollTo(0, y);
    }
}

const skeleton = () => `<div class='card sk' aria-busy='true' aria-label='Loading'><div class='sk-l'></div><div class='sk-l'></div><div class='sk-l s'></div></div>`;
const loading = (title, sub = '') => (title ? pageHeader(title, sub) : '') + skeleton();
const failed = (title, d) => pageHeader(title) + `<div class='card'><p class='sub' style='margin:0'>${E(d.error)}</p></div>`;

// ---------------------------------------------------------------- formatting
const NGN = new Intl.NumberFormat('en-NG', { style: 'currency', currency: 'NGN', maximumFractionDigits: 2 });
const money = n => NGN.format(Number(n) || 0).replace('NGN', '₦');
const moneyShort = n => {
    n = Number(n) || 0;
    return n >= 1e6 ? '₦' + (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'm' : n >= 1e3 ? '₦' + Math.round(n / 1e3) + 'k' : money(n);
};
const pct = (a, b) => b ? Math.round(100 * a / b) : 0;
const pill = (s, tone) => `<span class='sp sp-${tone || toneOf(s)}'>${E(s)}</span>`;
const toneOf = s => /^(paid|approved|active|present|published|in stock|available|done|returned|enrolled|accepted|success|in|resolved|closed|live)$/i.test(s) ? 'ok'
    : /^(pending|part|low|in progress|open|draft|on loan|review due|offered|exam booked|applied|late|out)$/i.test(s) ? 'wait'
        : /^(rejected|unpaid|out of stock|absent|failed|declined|reversed|revoked|urgent|void|all on loan)$/i.test(s) ? 'bad' : 'n';
const today = () => isoDate(new Date());
// "Dr. Ngozi Okeke" -> "Ngozi": greetings skip titles.
const greetName = n => (String(n || '').split(/\s+/).find(w => !/^(dr|mr|mrs|ms|miss|prof|engr|chief|pastor|rev|sir|alhaji|alhaja|hon)\.?$/i.test(w)) || String(n || '')).replace(/[.,]$/, '');
const tabsBar = (name, list, on) => `<div class='stabs' role='tablist'>${list.map(([k, l]) => `<button role='tab' aria-selected='${k === on}' data-stab='${name}:${k}'>${E(l)}</button>`).join('')}</div>`;
const TAB = {};
const empty = (msg) => `<div class='sempty'>${E(msg)}</div>`;

// ---------------------------------------------------------------- modal
function openModal(html, wide) {
    closeModal();
    const box = document.createElement('div');
    box.className = 'smodal';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.innerHTML = `<div class='smodal-box${wide ? ' wide' : ''}'><button class='smodal-x' data-mclose aria-label='Close'>${icon('x', 18)}</button>${html}</div>`;
    document.body.appendChild(box);
    const first = box.querySelector('input, select, textarea, button:not([data-mclose])');
    if (first) first.focus();
}
const closeModal = () => { const m = $('.smodal'); if (m) m.remove(); };
addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

// ---------------------------------------------------------------- forms
// field: {key, label, type, options, required, value}
function fieldHtml(f, value, dir) {
    const v = value == null ? '' : value, req = f.required ? ' required' : '', name = `name='${E(f.key)}'`;
    const label = `<span class='fl-l'>${E(f.label)}${f.required ? '' : " <span class='opt'>optional</span>"}</span>`;
    if (f.type === 'longtext')
        return `<label class='fl fw'>${label}<textarea class='ans' ${name}${req}>${E(v)}</textarea></label>`;
    if (f.type === 'select')
        return `<label class='fl'>${label}<select ${name}${req}><option value=''>Choose…</option>${f.options.map(o => `<option${o === v ? ' selected' : ''}>${E(o)}</option>`).join('')}</select></label>`;
    const pick = (list, fmt) => `<label class='fl'>${label}<select ${name}${req}><option value=''>Choose…</option>${list.map(o => `<option value='${E(o.id)}'${o.id === v ? ' selected' : ''}>${E(fmt(o))}</option>`).join('')}</select></label>`;
    if (f.type === 'student') return pick((dir || {}).students || [], s => s.name + (s.class_name ? ' · ' + s.class_name : ''));
    if (f.type === 'staff') return pick((dir || {}).staff || [], s => s.name);
    if (f.type === 'class') return pick((dir || {}).classes || [], k => k.name);
    if (f.type === 'course') return pick((dir || {}).courses || [], c => c.code + ' · ' + c.title);
    if (String(f.type).startsWith('record:')) {
        const list = (SC['rec:' + f.type.slice(7)] || {}).items || [];
        return pick(list.map(r => ({ id: r.id, name: r.data[Object.keys(r.data)[0]] || r.id })), r => r.name);
    }
    const type = { number: 'number', money: 'number', date: 'date', time: 'time' }[f.type] || 'text';
    return `<label class='fl'>${label}<input type='${type}' ${name} value='${E(v)}'${type === 'number' ? " step='any'" : ''}${req}></label>`;
}

function formValues(root) {
    const out = {};
    root.querySelectorAll('[name]').forEach(el => {
        if (el.type === 'checkbox') out[el.name] = el.checked;
        else out[el.name] = el.value;
    });
    return out;
}

// ---------------------------------------------------------------- directory (names for pickers)
const directory = page => load('dir', '/api/school/directory', page);

// ---------------------------------------------------------------- the records modules
const recMeta = key => RECORD_META.find(m => m.key === key);

pages.shub = () => {
    const groups = {};
    RECORD_META.forEach(m => (groups[m.group] = groups[m.group] || []).push(m));
    return pageHeader(UNI() ? 'Office' : 'School office', 'Everything the office keeps track of, in one place.') + Object.keys(groups).map(g => `<h3 class='shub-h'>${E(g)}</h3><div class='shub'>${groups[g].map(m => `<button class='card shub-t' data-v='rec-${m.key}'><span class='ic'>${icon(m.sensitive ? 'heart' : m.group === 'Campus' ? 'box' : m.group === 'People' ? 'users' : 'cal')}</span><b>${E(m.label)}</b><span class='sub'>${m.level === 'none' ? 'Your own requests' : m.sensitive ? 'Private: only your role sees these' : 'You can ' + E(m.level)}</span></button>`).join('')}</div>`).join('');
};

function recordsPage(key) {
    const m = recMeta(key);
    if (!m)
        return pageHeader('Not available') + empty('Your role does not include this module.');
    const st = TAB['rec-' + key] || { status: '', q: '' };
    const data = load('rec:' + key + ':' + st.status, `/api/school/records/${key}?status=${encodeURIComponent(st.status)}`, 'rec-' + key);
    if (m.fields.some(f => String(f.type).startsWith('record:')))
        m.fields.filter(f => String(f.type).startsWith('record:')).forEach(f => load('rec:' + f.type.slice(7), '/api/school/records/' + f.type.slice(7), 'rec-' + key));
    const canAdd = m.level === 'edit' || m.level === 'approve' || m.own;
    const head = pageHeader(m.label, m.sensitive ? 'Private records. Only roles given this module can open them.' : m.own && m.level === 'none' ? 'Your own requests.' : `${m.statuses.join(' · ')}`,
        canAdd ? `<button class='btn p' data-radd='${key}'>${icon('plus', 16)} New ${E(m.noun)}</button>` : '');
    if (!data)
        return head + skeleton();
    if (data.error)
        return head + empty(data.error);
    const cols = m.fields.filter(f => f.list).slice(0, 5);
    const q = (st.q || '').toLowerCase();
    const items = data.items.filter(r => !q || JSON.stringify(r.data).toLowerCase().includes(q) || Object.values(r.labels).join(' ').toLowerCase().includes(q));
    const cell = (r, f) => {
        const v = r.data[f.key];
        if (f.type === 'student' || f.type === 'staff' || f.type === 'class') return E(r.labels[f.key] || '');
        if (f.type === 'money') return v === '' || v == null ? '' : money(v);
        if (f.type === 'date') return v ? fmtDay(v) : '';
        if (String(f.type).startsWith('record:')) { const it = ((SC['rec:' + f.type.slice(7)] || {}).items || []).find(x => x.id === v); return E(it ? Object.values(it.data)[0] : ''); }
        return E(v == null ? '' : v);
    };
    return head + `<div class='sbar'><div class='chips'>${['', ...m.statuses].map(s => `<button class='${st.status === s ? 'on2' : ''}' data-rfilter='${key}:${E(s)}'>${s || 'All'}</button>`).join('')}</div><input class='ssearch' type='search' placeholder='Search' value='${E(st.q || '')}' data-rsearch='${key}' aria-label='Search ${E(m.label)}'></div>
<div class='card stable'>${items.length ? `<table class='tb'><thead><tr>${cols.map(f => `<th>${E(f.label)}</th>`).join('')}<th>Status</th><th></th></tr></thead><tbody>${items.map(r => `<tr><td>${cols.map(f => cell(r, f)).join('</td><td>')}</td><td>${pill(r.status)}</td><td class='ar'><button class='btn sm' data-ropen='${key}:${r.id}'>Open</button></td></tr>`).join('')}</tbody></table>` : empty(st.status || q ? 'Nothing matches.' : `No ${m.noun}s yet.`)}</div>`;
}

function recordForm(key, r) {
    const m = recMeta(key), dir = SC.dir || {};
    const editable = !r || m.level === 'edit' || m.level === 'approve' || (m.own && r.created_by_id === ME.id && r.status === m.statuses[0]);
    const statusBtns = r && !m.auto_status ? m.statuses.filter(s => s !== r.status && (m.approve.includes(s) ? m.level === 'approve' : editable || m.level !== 'none'))
        .map(s => `<button class='btn${m.approve.includes(s) ? ' p' : ''}' data-rstatus='${key}:${r.id}:${E(s)}'>${E(s)}</button>`).join('') : '';
    const stock = r && key === 'inventory' && (m.level === 'edit' || m.level === 'approve')
        ? `<div class='sstock'><b>Stock movement</b><div class='row'><label class='fl'>Change (+ in, − out)<input type='number' step='any' id='stk-n'></label><label class='fl'>Note<input id='stk-note' placeholder='Issued to JSS 2'></label><button class='btn' data-stock='${r.id}'>Record</button></div>${(r.data.moves || []).slice(0, 6).map(x => `<div class='sub'>${fmtWhen(x.at)} · ${x.change > 0 ? '+' : ''}${x.change} · ${E(x.note || '')} · ${E(x.by)}</div>`).join('')}</div>` : '';
    return `<h2>${r ? E(r.data[m.fields[0].key] && m.fields[0].type === 'text' ? r.data[m.fields[0].key] : m.noun) : 'New ' + E(m.noun)}</h2>${r ? `<p class='sub'>${pill(r.status)} Added by ${E(r.created_by || '—')} on ${fmtDay(r.created_at)}</p>` : ''}
<form class='sform' data-rsave='${key}:${r ? r.id : ''}'><fieldset ${editable ? '' : 'disabled'}><div class='sgrid'>${m.fields.filter(f => !(key === 'leave' && f.key === 'staff' && !can('hr', 'edit'))).map(f => fieldHtml(f, r ? r.data[f.key] : (f.type === 'date' && /date|start|leave/.test(f.key) ? '' : ''), dir)).join('')}</div></fieldset>
<div class='sform-foot'>${editable ? `<button class='btn p' type='submit'>${r ? 'Save changes' : 'Add'}</button>` : ''}${statusBtns}${r && (m.level === 'approve' || (m.own && r.created_by_id === ME.id && r.status === m.statuses[0])) ? `<button class='btn danger' type='button' data-rdel='${key}:${r.id}'>Delete</button>` : ''}</div></form>${stock}`;
}

function refreshRecords(key) {
    drop('rec:' + key);
    redrawSchool('rec-' + key);
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-mclose]') || t.classList.contains('smodal')) {
        closeModal();
        return;
    }
    if (x = t.closest('[data-stab]')) {
        const [name, k] = x.dataset.stab.split(':');
        TAB[name] = k;
        redrawSchool(currentPage);
        return;
    }
    if (x = t.closest('[data-radd]')) {
        const key = x.dataset.radd;
        if (!SC.dir) {
            SC.dir = await attempt(() => api.get('/api/school/directory')) || {};
        }
        openModal(recordForm(key, null), true);
        return;
    }
    if (x = t.closest('[data-ropen]')) {
        const [key, id] = x.dataset.ropen.split(':');
        if (!SC.dir) SC.dir = await attempt(() => api.get('/api/school/directory')) || {};
        const r = await attempt(() => api.get(`/api/school/records/${key}`)).then(d => d && d.items.find(i => i.id === id));
        if (r) openModal(recordForm(key, r), true);
        return;
    }
    if (x = t.closest('[data-rfilter]')) {
        const [key, s] = x.dataset.rfilter.split(':');
        TAB['rec-' + key] = { ...(TAB['rec-' + key] || {}), status: s };
        redrawSchool('rec-' + key);
        return;
    }
    if (x = t.closest('[data-rstatus]')) {
        const [key, id, s] = x.dataset.rstatus.split(':');
        if (await attempt(() => api.post(`/api/school/records/${key}/${id}/status`, { status: s }), { success: 'Updated' })) {
            closeModal();
            refreshRecords(key);
        }
        return;
    }
    if (x = t.closest('[data-rdel]')) {
        const [key, id] = x.dataset.rdel.split(':');
        if (confirm('Delete this record? This cannot be undone.') && await attempt(() => api.del(`/api/school/records/${key}/${id}`), { success: 'Deleted' })) {
            closeModal();
            refreshRecords(key);
        }
        return;
    }
    if (x = t.closest('[data-stock]')) {
        const id = x.dataset.stock, r = await attempt(() => api.post(`/api/school/records/inventory/${id}/stock`, { change: $('#stk-n').value, note: $('#stk-note').value }), { success: 'Stock updated' });
        if (r) {
            openModal(recordForm('inventory', r), true);
            refreshRecords('inventory');
        }
    }
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-rsave]');
    if (!f)
        return;
    e.preventDefault();
    const [key, id] = f.dataset.rsave.split(':'), body = formValues(f);
    const r = await attempt(() => id ? api.put(`/api/school/records/${key}/${id}`, body) : api.post(`/api/school/records/${key}`, body), { success: 'Saved' });
    if (r) {
        closeModal();
        refreshRecords(key);
    }
});

document.addEventListener('input', e => {
    const x = e.target.closest('[data-rsearch]');
    if (!x)
        return;
    const key = x.dataset.rsearch;
    TAB['rec-' + key] = { ...(TAB['rec-' + key] || {}), q: x.value };
    clearTimeout(x._t);
    x._t = setTimeout(() => { redrawSchool('rec-' + key); const s = $(`[data-rsearch='${key}']`); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
});

// One page per records module, registered from the server's definitions.
function registerRecordPages() {
    RECORD_META.forEach(m => {
        pages['rec-' + m.key] = () => recordsPage(m.key);
        PARENT_PAGE['rec-' + m.key] = 'shub';
    });
}

// "Reset password": a new temporary password, shown once, for when email cannot reach someone.
async function resetPasswordFor(id, who) {
    if (!confirm(`Give ${who} a new temporary password? Their old password stops working and they are signed out everywhere.`)) return;
    const r = await attempt(() => api.post(`/api/school/people/${id}/reset-password`, {}));
    if (!r) return;
    openModal(`<h2>New temporary password</h2><p>Share this with ${E(r.name)} (${E(r.email)}) yourself. It is shown only once. They will choose their own password when they sign in.</p><p class='stemp'>${E(r.temporary_password)}</p><div class='sform-foot'><button class='btn p' data-mclose>Done</button></div>`);
}
document.addEventListener('click', e => {
    const b = e.target.closest('[data-pwreset]');
    if (!b) return;
    e.preventDefault();
    resetPasswordFor(b.dataset.pwreset, b.dataset.who || 'this person');
});

// Table rows that open something (class 'sclick', with tabindex) open with Enter too.
addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const row = e.target.closest && e.target.closest('tr.sclick[tabindex]');
    if (row && e.target === row && !row.matches('[data-fopen]')) row.click();
});
