// ======================================================================
// school-payroll.js
// Monthly payroll from each staff member's salary set-up (on the Staff
// page): prepare a draft, have someone else approve it, download the bank
// schedule, mark it paid. Staff see their own payslips under My requests.
// ======================================================================

pages.spay = () => {
    const runs = load('payroll', '/api/school/payroll', 'spay');
    const month = isoDate(new Date()).slice(0, 7);
    const head = pageHeader('Payroll', 'Salaries come from each person’s pay set-up on the Staff page.',
        can('payroll', 'edit') ? `<form class='spay-new' data-payprep><input type='month' name='month' value='${month}' aria-label='Month'><button class='btn p' type='submit'>Prepare payroll</button></form>` : '');
    if (!runs) return loading('Payroll');
    if (runs.error) return failed('Payroll', runs);
    const open = TAB.payrun && SC['payrun:' + TAB.payrun];
    return head + `<div class='spay'><div class='card stable'>${runs.length ? `<table class='tb'><thead><tr><th>Month</th><th class='nr'>Net pay</th><th>Status</th><th>Prepared by</th></tr></thead><tbody>${runs.map(r => `<tr class='sclick${TAB.payrun === r.id ? ' on' : ''}' data-payopen='${r.id}' tabindex='0'><td><b>${monthName(r.month)}</b></td><td class='nr'>${money(r.total_net)}</td><td>${pill(r.status)}</td><td>${E(r.created_by)}</td></tr>`).join('')}</tbody></table>` : empty('No payroll yet. Set salaries on the Staff page, then prepare this month.')}</div>
${open ? payrunView(open) : ''}</div>`;
};

const monthName = m => new Date(m + '-01T12:00:00').toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });

function payrunView(r) {
    const mine = r.created_by === ME.name && ME.role !== 'admin';
    return `<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${monthName(r.month)}</b> ${pill(r.status)}<div class='sub'>${r.payslips.length} staff · net ${money(r.total_net)}${r.approved_by ? ' · approved by ' + E(r.approved_by) : ''}</div></div><div class='row' style='gap:8px'>
${r.status === 'draft' && can('payroll', 'edit') ? `<button class='btn' data-payredo='${r.month}'>Recalculate</button>` : ''}
${r.status === 'draft' && can('payroll', 'approve') ? (mine ? `<span class='sub'>Someone else must approve this</span>` : `<button class='btn p' data-payact='${r.id}:approve'>Approve</button>`) : ''}
${r.status !== 'draft' ? `<a class='btn' href='${apiBase()}/api/school/payroll/${r.id}/bank.csv' download>Bank schedule (CSV)</a>` : ''}
${r.status === 'approved' && can('payroll', 'edit') ? `<button class='btn p' data-payact='${r.id}:paid'>Mark as paid</button>` : ''}</div></div>
<table class='tb' style='margin-top:12px'><thead><tr><th>Staff</th><th>Bank</th><th class='nr'>Gross</th><th class='nr'>Deductions</th><th class='nr'>Net</th></tr></thead><tbody>${r.payslips.map(s => `<tr><td><b>${E(s.name)}</b></td><td class='sub'>${E(s.bank_name)} ${E(s.bank_account)}${!s.bank_account ? pill('No account number', 'bad') : ''}</td><td class='nr'>${money(s.gross)}</td><td class='nr'>${money(s.deductions)}</td><td class='nr'><b>${money(s.net)}</b></td></tr>`).join('')}</tbody></table></div>`;
}

async function openRun(id) {
    TAB.payrun = id;
    SC['payrun:' + id] = await attempt(() => api.get('/api/school/payroll/' + id));
    redrawSchool('spay');
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-payopen]')) return openRun(x.dataset.payopen);
    if (x = t.closest('[data-payact]')) {
        const [id, act] = x.dataset.payact.split(':');
        if (act === 'paid' && !confirm('Mark this payroll as paid? Do this after the bank transfer has gone through.')) return;
        if (await attempt(() => api.post(`/api/school/payroll/${id}/${act}`), { success: act === 'approve' ? 'Payroll approved' : 'Marked as paid' })) {
            drop('payroll', 'overview'); openRun(id);
        }
        return;
    }
    if (x = t.closest('[data-payredo]')) {
        const r = await attempt(() => api.post('/api/school/payroll', { month: x.dataset.payredo }), { success: 'Recalculated' });
        if (r) { drop('payroll'); openRun(r.id); }
    }
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-payprep]');
    if (!f) return;
    e.preventDefault();
    const r = await attempt(() => api.post('/api/school/payroll', formValues(f)), { success: 'Payroll prepared' });
    if (r) { drop('payroll'); openRun(r.id); }
});
