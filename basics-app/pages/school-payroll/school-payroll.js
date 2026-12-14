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

// Does the name the bank holds look like this staff member? (Any shared name, in any order.)
const nameMatches = (staff, bank) => {
    const words = x => new Set((x || '').toLowerCase().split(/[^a-z]+/).filter(w => w.length > 1));
    const a = words(staff);
    return [...words(bank)].some(w => a.has(w));
};

const monthName = m => new Date(m + '-01T12:00:00').toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });

function payrunView(r) {
    const mine = r.created_by_id === ME.id && ME.role !== 'admin';
    const paying = r.online && r.status === 'approved';
    const slips = r.payslips.filter(s => s.net > 0);
    const due = slips.filter(s => s.pay_status !== 'pending' && s.pay_status !== 'success');
    const dueTotal = due.reduce((t, s) => t + s.net, 0);
    const pending = slips.some(s => s.pay_status === 'pending');
    const unchecked = due.some(s => !s.account_name);
    const payCell = s => s.pay_status === 'success' ? pill('Paid', 'ok') : s.pay_status === 'pending' ? pill('Sending', 'wait')
        : s.pay_status === 'failed' ? pill('Failed', 'bad') : '';
    const acct = s => s.account_name ? (nameMatches(s.name, s.account_name) ? `<div class='spay-ok'>${icon('check', 13)} Bank name: ${E(s.account_name)}</div>`
        : `<div class='spay-err'>The bank says this account belongs to ${E(s.account_name)}, not ${E(s.name)}. Check the number before paying.</div>`) : s.pay_error ? `<div class='spay-err'>${E(s.pay_error)}</div>` : '';
    return `<div class='card'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${monthName(r.month)}</b> ${pill(r.status)}<div class='sub'>${r.payslips.length} staff · net ${money(r.total_net)}${r.approved_by ? ' · approved by ' + E(r.approved_by) : ''}</div></div><div class='row' style='gap:8px;flex-wrap:wrap'>
${r.status === 'draft' && can('payroll', 'edit') ? `<button class='btn' data-payredo='${r.month}'>Recalculate</button>` : ''}
${r.status === 'draft' && can('payroll', 'approve') ? (mine ? `<span class='sub'>Someone else must approve this</span>` : `<button class='btn p' data-payact='${r.id}:approve'>Approve</button>`) : ''}
${r.status !== 'draft' ? `<a class='btn' href='${apiBase()}/api/school/payroll/${r.id}/bank.csv' download>Bank schedule (CSV)</a>` : ''}
${paying && due.length && can('payroll', 'edit') ? `<button class='btn' data-paycheck='${r.id}'>Check bank accounts</button>` : ''}
${paying && pending ? `<button class='btn' data-payrefresh='${r.id}'>Refresh</button>` : ''}
${paying && due.length && can('payroll', 'approve') ? (mine ? `<span class='sub'>Someone else must send the money</span>` : `<button class='btn p' data-paysend='${r.id}' data-total='${dueTotal}'${unchecked ? ` disabled title='Check the bank accounts first'` : ''}>Pay ${money(dueTotal)} with Paystack</button>`) : ''}
${r.status === 'approved' && can('payroll', 'edit') && !pending ? `<button class='btn' data-payact='${r.id}:paid'>Mark as paid</button>` : ''}</div></div>
${r.status === 'approved' && !r.online && due.length && can('payroll', 'approve') ? `<p class='sub spay-how'>Paying from Basics with Paystack is off because Paystack is not connected on the server. Use the bank schedule for now.</p>` : ''}
${paying && due.length ? `<p class='sub spay-how'>${unchecked ? 'First <b>check the bank accounts</b>: the bank confirms the name on each one, so a wrong number is caught before any money moves.' : 'Accounts checked. Paying sends each salary from the school’s Paystack balance. Each staff member is notified when their money arrives.'}</p>` : ''}
<table class='tb' style='margin-top:12px'><thead><tr><th>Staff</th><th>Bank</th><th class='nr'>Gross</th><th class='nr'>Deductions</th><th class='nr'>Net</th>${paying || r.status === 'paid' ? '<th></th>' : ''}</tr></thead><tbody>${r.payslips.map(s => `<tr><td><b>${E(s.name)}</b></td><td class='sub'>${E(s.bank_name)} ${E(s.bank_account)}${!s.bank_account ? pill('No account number', 'bad') : ''}${acct(s)}</td><td class='nr'>${money(s.gross)}</td><td class='nr'>${money(s.deductions)}</td><td class='nr'><b>${money(s.net)}</b></td>${paying || r.status === 'paid' ? `<td>${payCell(s)}</td>` : ''}</tr>`).join('')}</tbody></table></div>`;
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
    if (x = t.closest('[data-paycheck]')) {
        x.disabled = true; x.textContent = 'Checking…';
        const r = await attempt(() => api.post(`/api/school/payroll/${x.dataset.paycheck}/check-accounts`));
        if (r) { SC['payrun:' + r.id] = r; redrawSchool('spay'); toast(r.payslips.some(s => s.net > 0 && !s.account_name && s.pay_status !== 'success') ? 'Some accounts need fixing on the Staff page' : 'Every account checked'); }
        else x.disabled = false;
        return;
    }
    if (x = t.closest('[data-payrefresh]')) {
        const r = await attempt(() => api.post(`/api/school/payroll/${x.dataset.payrefresh}/refresh`));
        if (r) { SC['payrun:' + r.id] = r; drop('payroll'); redrawSchool('spay'); }
        return;
    }
    if (x = t.closest('[data-paysend]')) {
        const r = SC['payrun:' + x.dataset.paysend], total = +x.dataset.total;
        const due = r.payslips.filter(s => s.net > 0 && s.pay_status !== 'pending' && s.pay_status !== 'success');
        openModal(`<h2>Send ${money(total)}?</h2><p class='sub'>${plural(due.length, 'salary', 'salaries')} for ${monthName(r.month)} will be sent from the school’s Paystack balance. Make sure the balance covers this plus Paystack’s transfer fees. This cannot be undone.</p>
<div class='card stable' style='margin:12px 0'><table class='tb'><tbody>${due.map(s => `<tr><td><b>${E(s.name)}</b><div class='sub'>${E(s.bank_name)} ${E(s.bank_account)} · bank name: ${E(s.account_name)}${nameMatches(s.name, s.account_name) ? '' : ` <span class='spay-warn'>does not match</span>`}</div></td><td class='nr'>${money(s.net)}</td></tr>`).join('')}</tbody></table></div>
<div class='sform-foot'><button class='btn p' data-paysendgo='${r.id}' data-total='${total}'>Send ${money(total)}</button><button class='btn' data-mclose>Cancel</button></div>`);
        return;
    }
    if (x = t.closest('[data-paysendgo]')) {
        x.disabled = true; x.textContent = 'Sending…';
        const r = await attempt(() => api.post(`/api/school/payroll/${x.dataset.paysendgo}/pay-online`, { confirm_total: +x.dataset.total }));
        closeModal();
        if (r) {
            SC['payrun:' + r.id] = r; drop('payroll', 'overview'); redrawSchool('spay');
            toast(r.refused ? `${plural(r.sent, 'transfer')} sent, ${r.refused} refused. See the reasons in the list.` : `${plural(r.sent, 'transfer')} sent. Each payslip turns Paid when the bank confirms.`);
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
