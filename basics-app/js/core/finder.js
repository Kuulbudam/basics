// ======================================================================
// finder.js
// "Search features": one box that finds any page or common task the person
// can use (Ctrl+K / Cmd+K, or the search button in the sidebar). Results come
// only from the menu this person already has, so nobody is shown a page their
// role cannot open. Tasks open the page (and tab) and press its button.
// ======================================================================

// Extra words people might type for each menu page.
const FINDER_WORDS = {
    sdash: 'overview dashboard summary statistics numbers', sstaff: 'teachers employees workers hire',
    sroles: 'permissions access rights who can', sstud: 'pupils learners admission enrol classes parents guardians',
    scourse: 'catalogue courses units', sfees: 'school fees invoices bills payments paystack debtors owing',
    sfin: 'expenses spending costs money out', spay: 'payroll salaries salary wages payslips',
    satt: 'attendance register roll call present absent', sres: 'results scores report cards broadsheet positions grades cgpa',
    qbank: 'question bank past questions exam questions', shub: 'office admissions leave store library welfare records',
    sann: 'notices announcements broadcast message', saudit: 'audit log history who changed',
    sset: 'settings school details terms sessions calendar grading', sme: 'my requests leave money payslip',
    acourse: 'courses subjects', analysis: 'analysis insights weak concepts performance', alerts: 'notifications',
    profile: 'profile account password', tcreate: 'new assignment test quiz create', sublist: 'submissions marking grading',
    lectures: 'lessons notes', basics: 'basics remediation', prep: 'exam prep practice jamb waec', myfees: 'fees pay',
};

// Tasks: [label, page, tab key + value or null, button to press or null, words].
const FINDER_TASKS = [
    ['Add a student', 'sstud', ['stud', 'students'], '[data-stnew]', 'enrol admit register new student'],
    ['Import students from a spreadsheet', 'sstud', ['stud', 'students'], '[data-simp]', 'csv excel upload bulk'],
    ['Add a parent', 'sstud', ['stud', 'students'], '[data-pnew]', 'guardian link parent'],
    [() => `Create a ${W('class')}`, 'sstud', ['stud', 'classes'], '[data-knew]', 'class arm form new'],
    ['Add a staff member', 'sstaff', null, '[data-snew]', 'teacher hire employee new staff'],
    ['Add a fee', 'sfees', ['fees', 'items'], '[data-fnew]', 'school fees charge price fee item'],
    ['Create term invoices', 'sfees', ['fees', 'invoices'], '[data-fgen]', 'bill generate invoices term fees'],
    ['See who owes fees', 'sfees', ['fees', 'debtors'], null, 'debtors owing unpaid arrears reminders'],
    ['See fee payments', 'sfees', ['fees', 'payments'], null, 'payments received receipts paystack'],
    ['Match a bank statement', 'sfees', ['fees', 'match'], null, 'reconcile transfers bank'],
    ['Record an expense', 'sfin', null, '[data-expnew]', 'spend cost purchase'],
    ['Take attendance', 'satt', null, null, 'register roll call mark present absent'],
    ['Enter or publish results', 'sres', null, null, 'scores report cards positions broadsheet'],
    ['Run payroll', 'spay', null, null, 'pay salary salaries staff wages'],
    [() => `Start a new ${W('term')}`, 'sset', null, '[data-termnew]', 'term session semester new term'],
    ['Post a notice', 'sann', null, null, 'announcement message broadcast parents'],
    ['Add a course', 'acourse', null, '[data-nc]', 'subject new course create'],
    ['New assignment', 'tcreate', null, null, 'test quiz create assignment'],
];

let finderSel = 0, finderList = [];

function finderItems() {
    const nav = (NAV_ITEMS[currentRole] || []).filter(n => n[1]);
    const has = v => nav.some(n => n[1] === v);
    const pagesList = nav.map(n => ({ label: n[0], page: n[1], icon: NAV_ICONS[n[0]] || 'grid', kind: 'Page', words: FINDER_WORDS[n[1]] || '' }));
    const tasks = FINDER_TASKS.filter(t => has(t[1]) || (t[3] === '[data-nc]' && SIDEBAR_ACTION[currentRole] && SIDEBAR_ACTION[currentRole][1] === 'data-nc'))
        .map(t => ({ label: typeof t[0] === 'function' ? t[0]() : t[0], page: t[1], tab: t[2], press: t[3], icon: 'plus', kind: 'Task', words: t[4] }));
    return [...tasks, ...pagesList];
}

function finderScore(item, q) {
    if (!q) return 1;
    const label = item.label.toLowerCase(), all = label + ' ' + item.words;
    let score = 0;
    for (const w of q.split(/\s+/).filter(Boolean)) {
        if (label.startsWith(w)) score += 6;
        else if (new RegExp('\\b' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).test(label)) score += 4;
        else if (new RegExp('\\b' + w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).test(all)) score += 2;
        else if (all.includes(w)) score += 1;
        else return 0;
    }
    return score + (item.kind === 'Task' ? 0.5 : 0);
}

function finderResults(q) {
    q = (q || '').trim().toLowerCase();
    const items = finderItems();
    if (!q) return [...items.filter(i => i.kind === 'Task').slice(0, 5), ...items.filter(i => i.kind === 'Page')];
    return items.map(i => [finderScore(i, q), i]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).map(x => x[1]).slice(0, 12);
}

function drawFinderList() {
    const box = $('#finder .fd-list');
    if (!box) return;
    finderList = finderResults($('#finder input').value);
    finderSel = Math.min(finderSel, Math.max(0, finderList.length - 1));
    box.innerHTML = finderList.length ? finderList.map((it, i) => `<button class='fd-it${i === finderSel ? ' on' : ''}' data-fdi='${i}' role='option' aria-selected='${i === finderSel}'><span class='fd-ic'>${icon(it.icon, 16)}</span><span class='fd-l'>${E(it.label)}</span><span class='fd-k'>${it.kind}</span></button>`).join('')
        : `<p class='fd-none'>Nothing matches. Try a word like “fees”, “results” or “attendance”.</p>`;
    const on = box.querySelector('.on');
    if (on) on.scrollIntoView({ block: 'nearest' });
}

function openFinder() {
    if ($('#finder')) return;
    const el = document.createElement('div');
    el.id = 'finder';
    el.innerHTML = `<div class='fd-box' role='dialog' aria-label='Search features'><div class='fd-in'>${icon('search', 18)}<input type='search' placeholder='What do you want to do? e.g. add a fee, take attendance' aria-label='Search features' autocomplete='off'><kbd>Esc</kbd></div><div class='fd-list' role='listbox'></div></div>`;
    document.body.appendChild(el);
    finderSel = 0;
    drawFinderList();
    el.querySelector('input').focus();
}

const closeFinder = () => { const f = $('#finder'); if (f) f.remove(); };

function runFinder(it) {
    closeFinder();
    if (!it) return;
    if (it.press === '[data-nc]') { const b = document.querySelector('[data-nc]'); if (b) b.click(); return; }
    if (it.tab) TAB[it.tab[0]] = it.tab[1];
    if (it.page === 'tcreate' && typeof newBuilder === 'function') newBuilder();
    showPage(it.page);
    if (!it.press) return;
    // School pages load their data first: wait for the button to appear, then press it.
    let tries = 0;
    const press = () => {
        const b = document.querySelector('#v-' + it.page + ' ' + it.press);
        if (b) b.click();
        else if (++tries < 40) setTimeout(press, 100);
    };
    press();
}

document.addEventListener('click', e => {
    if (e.target.closest('[data-find]')) { openFinder(); return; }
    const f = $('#finder');
    if (!f) return;
    const it = e.target.closest('[data-fdi]');
    if (it) runFinder(finderList[+it.dataset.fdi]);
    else if (!e.target.closest('.fd-box')) closeFinder();
});

document.addEventListener('input', e => {
    if (e.target.closest('#finder')) { finderSel = 0; drawFinderList(); }
});

document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && typeof ME !== 'undefined' && ME) {
        e.preventDefault();
        $('#finder') ? closeFinder() : openFinder();
        return;
    }
    if (!$('#finder')) return;
    if (e.key === 'Escape') { e.stopPropagation(); closeFinder(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); finderSel = Math.min(finderSel + 1, finderList.length - 1); drawFinderList(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); finderSel = Math.max(finderSel - 1, 0); drawFinderList(); }
    else if (e.key === 'Enter') { e.preventDefault(); runFinder(finderList[finderSel]); }
}, true);
