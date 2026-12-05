// ======================================================================
// school-audit.js
// The audit log: who did what and when, for money, records, roles and
// accounts. Read-only; nobody can edit it.
// ======================================================================

pages.saudit = () => {
    const q = TAB.audq || '';
    const d = load('audit:' + q, '/api/school/audit?q=' + encodeURIComponent(q), 'saudit');
    const head = pageHeader('Audit log', 'Every change to money, records, roles and accounts. It cannot be edited.') +
        `<div class='sbar'><span class='sub'>Latest 300 entries</span><input class='ssearch' type='search' placeholder='Search actions, people, details' value='${E(q)}' data-audq aria-label='Search the audit log'></div>`;
    if (!d) return head + loading('', '');
    if (d.error) return head + empty(d.error);
    return head + `<div class='card stable'>${d.length ? `<table class='tb'><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Detail</th></tr></thead><tbody>${d.map(a => `<tr><td class='sub'>${fmtWhen(a.at)}</td><td>${E(a.by)}</td><td>${E(a.action.replace(/_/g, ' '))}</td><td class='saud-d'>${E(a.detail)}</td></tr>`).join('')}</tbody></table>` : empty('Nothing found.')}</div>`;
};

document.addEventListener('input', e => {
    if (!e.target.matches('[data-audq]')) return;
    clearTimeout(e.target._t);
    e.target._t = setTimeout(() => { TAB.audq = e.target.value; redrawSchool('saudit'); const s = $('[data-audq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 350);
});
