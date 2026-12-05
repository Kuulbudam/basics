// ======================================================================
// school-expenses.js
// Spending requests and approvals. Anyone on staff can ask; people with the
// finance module see everything, approvers decide (never their own request),
// and the accountant marks approved spending as paid.
// ======================================================================

const EXP_CATS = ['General', 'Teaching materials', 'Maintenance', 'Utilities', 'Food', 'Transport', 'ICT', 'Events', 'Salaries', 'Other'];

function expensesTable(d, mine) {
    const st = TAB.expst || '', rows = d.expenses.filter(x => !st || x.status === st);
    return `<div class='sbar'><div class='chips'>${[['', 'All'], ['pending', 'Waiting'], ['approved', 'Approved'], ['paid', 'Paid'], ['rejected', 'Rejected']].map(([k, l]) => `<button class='${st === k ? 'on2' : ''}' data-expst='${k}'>${l}</button>`).join('')}</div></div>
<div class='card stable'>${rows.length ? `<table class='tb'><thead><tr><th>Request</th>${mine ? '' : '<th>Asked by</th>'}<th>Category</th><th class='nr'>Amount</th><th>Status</th><th></th></tr></thead><tbody>${rows.map(x => `<tr><td><b>${E(x.title)}</b><div class='sub'>${fmtDay(x.created_at)}${x.note ? ' · ' + E(x.note) : ''}</div></td>${mine ? '' : `<td>${E(x.requester)}</td>`}<td>${E(x.category)}</td><td class='nr'>${money(x.amount)}</td><td>${pill(x.status)}${x.decider ? `<div class='sub'>${E(x.decider)}</div>` : ''}</td><td class='ar'>${x.status === 'pending' && d.can_approve && (x.requested_by !== ME.id || ME.role === 'admin') ? `<button class='btn sm p' data-expd='${x.id}:approved'>Approve</button> <button class='btn sm' data-expd='${x.id}:rejected'>Reject</button>` : x.status === 'approved' && can('finance', 'edit') ? `<button class='btn sm' data-expd='${x.id}:paid'>Mark paid</button>` : ''}</td></tr>`).join('')}</tbody></table>` : empty('No requests here.')}</div>`;
}

const expenseForm = () => `<h2>Ask to spend money</h2><p class='sub'>Your request goes to whoever approves spending.</p><form class='sform' data-expsave><div class='sgrid'>${fieldHtml({ key: 'title', label: 'What is it for?', required: true })}${fieldHtml({ key: 'amount', label: 'Amount (₦)', type: 'number', required: true })}${fieldHtml({ key: 'category', label: 'Category', type: 'select', options: EXP_CATS, required: true }, 'General')}${fieldHtml({ key: 'department', label: 'Department' })}${fieldHtml({ key: 'note', label: 'Details', type: 'longtext' })}</div><div class='sform-foot'><button class='btn p' type='submit'>Send request</button></div></form>`;

pages.sfin = () => {
    const d = load('expenses', '/api/school/expenses', 'sfin');
    const head = pageHeader('Expenses', 'Spending requests, approvals and what has been spent.', `<button class='btn p' data-expnew>${icon('plus', 16)} New request</button>`);
    if (!d) return loading('Expenses');
    if (d.error) return failed('Expenses', d);
    const cats = Object.entries(d.by_category).sort((a, b) => b[1] - a[1]), max = cats.length ? cats[0][1] : 1;
    const waiting = d.expenses.filter(x => x.status === 'pending');
    return head + `<div class='kpis'><div class='card kpi'><div class='sub'>Waiting for a decision</div><div class='big'>${waiting.length}</div><div class='sub'>${money(waiting.reduce((a, x) => a + x.amount, 0))}</div></div>
<div class='card kpi'><div class='sub'>Approved or paid</div><div class='big'>${moneyShort(cats.reduce((a, c) => a + c[1], 0))}</div><div class='sub'>All time</div></div></div>
${cats.length ? `<div class='card' style='margin-bottom:16px'><b>Spending by category</b>${cats.map(([c, v]) => `<div class='scat'><span>${E(c)}</span><span class='scat-b'><i style='width:${Math.max(3, 100 * v / max)}%'></i></span><b>${moneyShort(v)}</b></div>`).join('')}</div>` : ''}
${expensesTable(d, false)}`;
};

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-expnew]')) return openModal(expenseForm());
    if (x = t.closest('[data-expst]')) { TAB.expst = x.dataset.expst; return redrawSchool(currentPage); }
    if (x = t.closest('[data-expd]')) {
        const [id, action] = x.dataset.expd.split(':');
        const note = action === 'rejected' ? prompt('Reason for rejecting (the requester sees this)') : '';
        if (note === null) return;
        if (await attempt(() => api.post(`/api/school/expenses/${id}/decide`, { action, note }), { success: 'Updated' })) {
            drop('expenses', 'overview'); redrawSchool(currentPage);
        }
    }
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-expsave]');
    if (!f) return;
    e.preventDefault();
    if (await attempt(() => api.post('/api/school/expenses', formValues(f)), { success: 'Request sent' })) {
        closeModal(); drop('expenses', 'mine'); redrawSchool(currentPage);
    }
});
