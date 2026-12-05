// ======================================================================
// school-me.js
// For every member of staff: their own leave requests, spending requests,
// maintenance reports and payslips.
// ======================================================================

pages.sme = () => {
    const tab = TAB.me || 'leave';
    const head = pageHeader('My requests', 'Ask for leave or money, report something broken, and see your payslips.') +
        tabsBar('me', [['leave', 'Leave'], ['spend', 'Spending'], ['fix', 'Maintenance'], ['pay', 'Payslips']], tab);
    if (tab === 'pay') {
        const p = load('payslips', '/api/school/me/payslips', 'sme');
        if (!p) return head + loading('', '');
        return head + (p.length ? `<div class='smepay'>${p.map(s => `<div class='card'><div class='row' style='justify-content:space-between'><b>${monthName(s.month)}</b><b>${money(s.net)}</b></div>${s.lines.map(l => `<div class='sline'><span>${E(l.label)}</span><span>${l.kind === 'deduction' ? '−' : ''}${money(l.amount)}</span></div>`).join('')}<div class='sline'><span>Net pay</span><b>${money(s.net)}</b></div></div>`).join('')}</div>` : `<div class='card'>${empty('No payslips yet.')}</div>`);
    }
    if (tab === 'spend') {
        const d = load('expenses', '/api/school/expenses', 'sme');
        if (!d) return head + loading('', '');
        if (d.error) return head + empty(d.error);
        const mine = { ...d, expenses: d.expenses.filter(x => x.requested_by === ME.id), can_approve: false };
        return head + `<div class='sform-foot' style='margin:0 0 12px'><button class='btn p' data-expnew>${icon('plus', 16)} Ask to spend money</button></div>` + expensesTable(mine, true);
    }
    const key = tab === 'fix' ? 'maintenance' : 'leave';
    if (!recMeta(key)) return head + `<div class='card'>${empty('Not available for your account.')}</div>`;
    const d = load('mine:' + key, '/api/school/records/' + key, 'sme');
    if (!d) return head + loading('', '');
    if (d.error) return head + empty(d.error);
    const mine = d.items.filter(r => r.created_by_id === ME.id || r.data.staff === ME.id);
    const m = recMeta(key);
    return head + `<div class='sform-foot' style='margin:0 0 12px'><button class='btn p' data-radd='${key}'>${icon('plus', 16)} ${key === 'leave' ? 'Ask for leave' : 'Report a problem'}</button></div>
<div class='card stable'>${mine.length ? `<table class='tb'><thead><tr>${m.fields.filter(f => f.list && f.key !== 'staff').slice(0, 4).map(f => `<th>${E(f.label)}</th>`).join('')}<th>Status</th><th></th></tr></thead><tbody>${mine.map(r => `<tr>${m.fields.filter(f => f.list && f.key !== 'staff').slice(0, 4).map(f => `<td>${f.type === 'date' && r.data[f.key] ? fmtDay(r.data[f.key]) : E(r.data[f.key] ?? '')}</td>`).join('')}<td>${pill(r.status)}</td><td class='ar'><button class='btn sm' data-ropen='${key}:${r.id}'>Open</button></td></tr>`).join('')}</tbody></table>` : empty(key === 'leave' ? 'You have not asked for leave yet.' : 'You have not reported anything yet.')}</div>`;
};

// Records saved from this page should refresh it too.
document.addEventListener('submit', e => {
    if (e.target.closest('[data-rsave]') && currentPage === 'sme')
        setTimeout(() => { drop('mine'); redrawSchool('sme'); }, 400);
});
