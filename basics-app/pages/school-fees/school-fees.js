// ======================================================================
// school-fees.js
// Fees for the current term: fee items, invoices per student, discounts
// (approved by someone else), payments and receipts, the debtors list with
// reminders to parents, and matching a bank statement to students.
// ======================================================================

pages.sfees = () => {
    const tab = TAB.fees || 'invoices', edit = can('fees', 'edit');
    const terms = load('terms', '/api/school/terms', 'sfees');
    const head = pageHeader('Fees', terms && terms.length ? E((terms.find(t => t.current) || terms[0]).label) : `Set up a ${W('term')} to start.`,
        edit && tab === 'items' ? `<button class='btn p' data-fnew>${icon('plus', 16)} New fee</button>` : edit && tab === 'invoices' ? `<button class='btn p' data-fgen>Create or update invoices</button>` : '')
        + tabsBar('fees', [['invoices', 'Invoices'], ['items', 'Fee items'], ['debtors', 'Debtors'], ['payments', 'Payments'], ...(edit ? [['match', 'Bank statement']] : [])], tab);
    if (!terms) return head + loading('', '');
    if (!terms.length) return head + `<div class='card'>${empty(`No ${W('term')} is set up yet. Add the current ${W('term')} on the Students page (${W('Term')}s tab).`)}</div>`;
    if (tab === 'items') return head + feeItems();
    if (tab === 'debtors') return head + debtorsView();
    if (tab === 'payments') return head + paymentsView();
    if (tab === 'match') return head + matchView();
    return head + invoicesView();
};

function invoicesView() {
    const d = load('invoices', '/api/school/fees/invoices', 'sfees');
    if (!d) return loading('', '');
    if (d.error) return empty(d.error);
    const s = d.summary, st = TAB.invst || '', q = (TAB.invq || '').toLowerCase();
    const rows = d.invoices.filter(i => (!st || i.status === st) && (!q || (i.student + i.class_name + i.number).toLowerCase().includes(q)));
    return `<div class='kpis'>
<div class='card kpi'><div class='sub'>Expected</div><div class='big'>${moneyShort(s.expected)}</div><div class='sub'>${s.count} invoices</div></div>
<div class='card kpi'><div class='sub'>Collected</div><div class='big'>${moneyShort(s.collected)}</div><div class='sub'>${pct(s.collected, s.expected)}% of expected</div></div>
<div class='card kpi'><div class='sub'>Outstanding</div><div class='big'>${moneyShort(s.outstanding)}</div><div class='sub'>${s.count - s.paid_in_full} not fully paid</div></div></div>
${d.pending_discounts.length && can('fees', 'approve') ? `<div class='card sfpend'><b>Discounts waiting for approval</b>${d.pending_discounts.map(p => `<div class='sline'><span>${E(p.student)} · ${E(p.label)} <span class='sub'>asked by ${E(p.requested_by)}</span></span><span><b>${money(p.amount)}</b> ${p.requested_by === ME.name && ME.role !== 'admin' ? `<span class='sub'>Needs someone else</span>` : `<button class='btn sm p' data-fdec='${p.id}:1'>Approve</button> <button class='btn sm' data-fdec='${p.id}:0'>Reject</button>`}</span></div>`).join('')}</div>` : ''}
<div class='sbar'><div class='chips'>${[['', 'All'], ['unpaid', 'Unpaid'], ['part', 'Part paid'], ['paid', 'Paid']].map(([k, l]) => `<button class='${st === k ? 'on2' : ''}' data-finvst='${k}'>${l}</button>`).join('')}</div><input class='ssearch' type='search' placeholder='Search student or invoice' value='${E(TAB.invq || '')}' data-finvq aria-label='Search invoices'></div>
<div class='card stable'>${rows.length ? `<table class='tb'><thead><tr><th>Student</th><th>${W('Class')}</th><th>Invoice</th><th class='nr'>Due</th><th class='nr'>Paid</th><th class='nr'>Balance</th><th>Status</th></tr></thead><tbody>${rows.map(i => `<tr class='sclick' data-fopen='${i.id}' tabindex='0'><td><b>${E(i.student)}</b></td><td>${E(i.class_name)}</td><td class='sub'>${E(i.number)}</td><td class='nr'>${money(i.due)}</td><td class='nr'>${money(i.paid)}</td><td class='nr'><b>${money(i.balance)}</b></td><td>${pill({ unpaid: 'Unpaid', part: 'Part', paid: 'Paid', void: 'Void' }[i.status], toneOf(i.status))}</td></tr>`).join('')}</tbody></table>` : empty(d.invoices.length ? 'Nothing matches.' : UNI() ? 'No invoices yet. Add fee items for this semester, then create invoices. University fees are usually billed in the first semester of the session.' : 'No invoices yet. Add fee items, put students in classes, then create invoices.')}</div>`;
}

function invoiceModal(inv) {
    const edit = can('fees', 'edit'), items = (SC.feeitems || {}).items || [];
    const optional = items.filter(f => f.optional && !inv.lines.some(l => l.fee_item_id === f.id));
    return `<h2>${E(inv.student)}</h2><p class='sub'>${E(inv.number)} · ${E(inv.class_name)} · ${pill({ unpaid: 'Unpaid', part: 'Part paid', paid: 'Paid', void: 'Void' }[inv.status], toneOf(inv.status))}</p>
<div class='sinv'>${inv.lines.map(l => `<div class='sline${l.status !== 'active' ? ' dim' : ''}'><span>${l.kind === 'discount' ? 'Discount: ' : ''}${E(l.label)} ${l.status !== 'active' ? pill(l.status === 'pending' ? 'Waiting for approval' : 'Rejected') : ''}</span><span>${l.kind === 'discount' ? '−' : ''}${money(l.amount)}${can('fees', 'approve') ? ` <button class='slink' data-fline='${l.id}' aria-label='Remove ${E(l.label)}'>Remove</button>` : ''}</span></div>`).join('')}
<div class='sline tot'><span>Due</span><b>${money(inv.due)}</b></div><div class='sline'><span>Paid</span><b>${money(inv.paid)}</b></div><div class='sline tot'><span>Balance</span><b>${money(inv.balance)}</b></div></div>
${inv.payments.length ? `<h3 class='sfh'>Payments</h3>${inv.payments.map(p => `<div class='sline'><span>${fmtDay(p.paid_at || p.created_at)} · ${E(p.method)} · <span class='sub'>${E(p.reference)}</span> ${p.status !== 'success' ? pill(p.status) : ''}</span><span><b>${money(p.amount)}</b> ${p.status === 'success' ? `<button class='btn sm' data-freceipt='${p.id}'>Receipt</button>` : ''}${p.status === 'success' && p.method !== 'paystack' && can('fees', 'approve') ? ` <button class='slink' data-frev='${p.id}'>Reverse</button>` : ''}</span></div>`).join('')}` : ''}
${edit && inv.status !== 'void' ? `<h3 class='sfh'>Record a payment</h3><form class='sform' data-fpay='${inv.id}'><div class='sgrid'>${fieldHtml({ key: 'amount', label: 'Amount (₦)', type: 'number', required: true }, inv.balance || '')}${fieldHtml({ key: 'method', label: 'Method', type: 'select', options: ['cash', 'pos', 'transfer', 'cheque'], required: true }, 'transfer')}${fieldHtml({ key: 'reference', label: 'Bank or teller reference' })}${fieldHtml({ key: 'payer', label: 'Paid by' })}${fieldHtml({ key: 'paid_at', label: 'Date paid', type: 'date' }, today())}</div><div class='sform-foot'><button class='btn p' type='submit'>Record payment</button></div></form>
<h3 class='sfh'>Add to this invoice</h3><form class='sform' data-fline-add='${inv.id}'><div class='sgrid'><label class='fl'>Type<select name='kind'><option value='discount'>Discount or scholarship</option><option value='fee'>Extra fee</option></select></label>${optional.length ? `<label class='fl'><span class='fl-l'>Optional fee <span class='opt'>optional</span></span><select name='fee_item_id'><option value=''>None</option>${optional.map(f => `<option value='${f.id}'>${E(f.name)} · ${money(f.amount)}</option>`).join('')}</select></label>` : ''}${fieldHtml({ key: 'label', label: 'Label (e.g. Sibling discount)' })}${fieldHtml({ key: 'amount', label: 'Amount (₦)', type: 'number' })}</div><p class='sub'>${can('fees', 'approve') ? 'Discounts you add apply straight away.' : 'Discounts wait for someone who can approve fees.'}</p><div class='sform-foot'><button class='btn' type='submit'>Add</button></div></form>` : ''}`;
}

function receiptModal(r) {
    return `<div class='srcpt'><div class='row' style='justify-content:space-between;align-items:flex-start'><div><b class='srcpt-s'>${E(r.school)}</b><div class='sub'>Official receipt</div></div><div class='ar'><b>${E(r.receipt_no)}</b><div class='sub'>${fmtDay(r.paid_at)}</div></div></div>
<div class='srcpt-amt'>${money(r.amount)}</div>${r.purpose ? `<div class='srcpt-for'><span class='sub'>Payment for</span><b>${E(r.purpose)}</b></div>` : ''}<div class='sline'><span>Student</span><b>${E(r.student)}</b></div><div class='sline'><span>${W('matric')}</span><span>${E(r.matric)}</span></div><div class='sline'><span>${W('Class')}</span><span>${E(r.class_name)}</span></div><div class='sline'><span>Invoice</span><span>${E(r.invoice)}</span></div><div class='sline'><span>Method</span><span>${E(r.method)} · ${E(r.reference)}</span></div>${r.payer ? `<div class='sline'><span>Paid by</span><span>${E(r.payer)}</span></div>` : ''}${(r.items || []).length ? `<div class='srcpt-items'><span class='sub'>Invoice items</span>${r.items.map(i => `<div class='sline'><span>${E(i.label)}</span><span>${money(i.amount)}</span></div>`).join('')}</div>` : ''}<div class='sline'><span>Balance after this payment</span><b>${money(r.balance_after)}</b></div></div><div class='sform-foot noprint'><button class='btn p' data-print>Print or save as PDF</button></div>`;
}

function feeItems() {
    const d = load('feeitems', '/api/school/fees/items', 'sfees');
    if (!d) return loading('', '');
    if (d.error) return empty(d.error);
    const total = d.items.filter(i => !i.optional && !i.class_id && !i.section && i.basis === 'flat' && !i.department && !i.level).reduce((a, i) => a + i.amount, 0);
    return `<p class='sub'>${UNI() ? 'Every student gets the fees for the whole university, their faculty and their level group. Optional fees (hostel, shuttle) are added per student.' : 'Every student gets the fees for the whole school, their section and their class. Optional fees (bus, lunch) are added per student.'}</p>
<div class='card stable'>${d.items.length ? `<table class='tb'><thead><tr><th>Fee</th><th>Applies to</th><th class='nr'>Amount</th><th></th></tr></thead><tbody>${d.items.map(i => `<tr><td><b>${E(i.name)}</b> ${i.optional ? pill('Optional', 'n') : ''}</td><td>${feeAppliesTo(i)}</td><td class='nr'>${money(i.amount)}${i.basis === 'per_unit' ? `<span class='sub'> /unit</span>` : ''}</td><td class='ar'>${can('fees', 'edit') ? `<button class='btn sm' data-fedit='${i.id}'>Edit</button>` : ''}</td></tr>`).join('')}<tr><td colspan='2' class='sub'>Every student pays at least</td><td class='nr'><b>${money(total)}</b></td><td></td></tr></tbody></table>` : empty('No fees yet for this term.')}</div>`;
}

function feeForm(i) {
    const dir = SC.dir || {}, sections = [...new Set((dir.classes || []).map(c => c.section).filter(Boolean))], uni = UNI();
    const basis = (i && i.basis) || 'flat';
    const levels = [...new Set((dir.classes || []).map(c => c.level).filter(Boolean))].sort();
    return `<h2>${i ? 'Edit fee' : 'New fee'}</h2><form class='sform' data-fsave='${i ? i.id : ''}'><div class='sgrid'>${fieldHtml({ key: 'name', label: 'Name', required: true }, i ? i.name : '')}${fieldHtml({ key: 'amount', label: uni ? 'Amount (₦), or ₦ per unit' : 'Amount (₦)', type: 'number', required: true }, i ? i.amount : '')}
${uni ? `<label class='fl'>Charged<select name='basis' data-fbasis><option value='flat'${basis === 'flat' ? ' selected' : ''}>Once per student</option><option value='per_unit'${basis === 'per_unit' ? ' selected' : ''}>Per registered credit unit</option><option value='course'${basis === 'course' ? ' selected' : ''}>Only to students taking one course</option></select></label>
<label class='fl' data-fcourse${basis === 'course' ? '' : ' hidden'}>Course<select name='course_id'><option value=''>Choose…</option>${(dir.courses || []).map(c => `<option value='${c.course_id}'${i && i.course_id === c.course_id ? ' selected' : ''}>${E(c.code)} · ${E(c.title)}</option>`).join('')}</select></label>
<label class='fl'><span class='fl-l'>Department <span class='opt'>optional</span></span><select name='department'><option value=''>All departments</option>${(dir.departments || []).map(d => `<option${i && i.department === d.name ? ' selected' : ''}>${E(d.name)}</option>`).join('')}</select></label>
<label class='fl'><span class='fl-l'>Level <span class='opt'>optional</span></span><select name='level'><option value=''>All levels</option>${(levels.length ? levels : ['100', '200', '300', '400', '500']).map(l => `<option value='${E(l)}'${i && i.level === l ? ' selected' : ''}>${E(l)}L</option>`).join('')}</select></label>` : ''}
<label class='fl'><span class='fl-l'>${uni ? 'Faculty or level group' : 'Applies to'} <span class='opt'>optional</span></span><select name='applies'><option value=''>${uni ? 'Any' : 'Every student'}</option>${sections.map(s => `<option value='section:${E(s)}'${i && i.section === s ? ' selected' : ''}>${E(s)}${uni ? '' : ' section'}</option>`).join('')}${(dir.classes || []).map(c => `<option value='class:${c.id}'${i && i.class_id === c.id ? ' selected' : ''}>${E(c.name)} only</option>`).join('')}</select></label></div>
<label class='kp'><input type='checkbox' name='optional' ${i && i.optional ? 'checked' : ''}><span>Optional: added only to students who take it (${uni ? 'hostel, shuttle' : 'bus, lunch, boarding'})</span></label>
<p class='sub'>${uni ? 'Per-unit and per-course fees follow each student\'s approved course registration, and invoices update when it changes. ' : ''}Changing an amount updates invoices that already include this fee.</p><div class='sform-foot'><button class='btn p' type='submit'>Save fee</button>${i && can('fees', 'approve') ? `<button class='btn danger' type='button' data-fdel='${i.id}'>Delete fee</button>` : ''}</div></form>`;
}

function feeAppliesTo(i) {
    const bits = [];
    if (i.basis === 'per_unit') bits.push('Per credit unit');
    if (i.basis === 'course') bits.push(i.course ? 'Students taking ' + E(i.course) : 'One course');
    if (i.department) bits.push(E(i.department));
    if (i.level) bits.push(E(i.level) + 'L');
    if (i.class_name) bits.push(E(i.class_name));
    else if (i.section) bits.push(E(i.section) + (UNI() ? '' : ' section'));
    return bits.join(' · ') || 'Every student';
}

function debtorsView() {
    const d = load('debtors', '/api/school/fees/debtors', 'sfees');
    if (!d) return loading('', '');
    if (d.error) return empty(d.error);
    const ages = ['0-29', '30-59', '60-89', '90+'], sum = a => d.filter(x => x.age === a).reduce((s, x) => s + x.balance, 0);
    return `<div class='kpis'>${ages.map(a => `<div class='card kpi'><div class='sub'>${a} days</div><div class='big'>${moneyShort(sum(a))}</div><div class='sub'>${d.filter(x => x.age === a).length} families</div></div>`).join('')}</div>
${can('fees', 'edit') && d.length ? `<div class='sbar'><span class='sub'>Reminders go to each family's parent account. Families with no parent linked are skipped.</span><button class='btn p' data-fremind>Send reminders to all ${d.length}</button></div>` : ''}
<div class='card stable'>${d.length ? `<table class='tb'><thead><tr><th>Student</th><th>${W('Class')}</th><th class='nr'>Balance</th><th>Age</th><th>Parents</th></tr></thead><tbody>${d.map(x => `<tr class='sclick' data-fopen='${x.id}' tabindex='0'><td><b>${E(x.student)}</b></td><td>${E(x.class_name)}</td><td class='nr'><b>${money(x.balance)}</b></td><td>${pill(x.age + ' days', x.days >= 60 ? 'bad' : x.days >= 30 ? 'wait' : 'n')}</td><td>${x.parents.map(p => E(p.name) + (p.phone ? ` <span class='sub'>${E(p.phone)}</span>` : '')).join('<br>') || `<span class='sub'>None linked</span>`}</td></tr>`).join('')}</tbody></table>` : empty(`Nobody owes anything this ${W('term')}.`)}</div>`;
}

function paymentsView() {
    const d = load('payments', '/api/school/fees/payments', 'sfees');
    if (!d) return loading('', '');
    if (d.error) return empty(d.error);
    return `<div class='card stable'>${d.length ? `<table class='tb'><thead><tr><th>Date</th><th>Student</th><th>Method</th><th>Reference</th><th class='nr'>Amount</th><th>Status</th><th></th></tr></thead><tbody>${d.map(p => `<tr><td>${fmtDay(p.paid_at || p.created_at)}</td><td>${E(p.student)}</td><td>${E(p.method)}</td><td class='sub'>${E(p.reference)}</td><td class='nr'>${money(p.amount)}</td><td>${pill(p.status)}</td><td class='ar'>${p.status === 'success' ? `<button class='btn sm' data-freceipt='${p.id}'>Receipt</button>` : ''}</td></tr>`).join('')}</tbody></table>` : empty('No payments yet.')}</div>`;
}

function matchView() {
    const m = SC.match;
    return `<div class='card'><b>Match a bank statement</b><p class='sub'>Paste transfers from your bank statement, one per line: date, amount, narration. Basics suggests the student each one is for, from names and admission numbers in the narration and the amount. You confirm each match.</p>
<textarea class='ans' id='fstmt' rows='6' placeholder='2026-10-01, 150000, TRF FROM ADEYEMI STELLA FEES&#10;2026-10-02, 75000, VIC/23/014 SCHOOL FEES'>${E(TAB.stmt || '')}</textarea><div class='sform-foot'><button class='btn p' data-fmatch>Suggest matches</button></div></div>
${m ? `<div class='card stable'><table class='tb'><thead><tr><th>Narration</th><th class='nr'>Amount</th><th>Best match</th><th></th></tr></thead><tbody>${m.map((x, i) => `<tr><td>${E(x.narration)}</td><td class='nr'>${money(x.amount)}</td><td>${x.matches.length ? `<select data-fmsel='${i}' aria-label='Student for this transfer'>${x.matches.map(c => `<option value='${c.invoice_id}'>${E(c.student)} · owes ${money(c.balance)} · ${c.confidence}</option>`).join('')}</select>` : `<span class='sub'>No likely student. Record it by hand from Invoices.</span>`}</td><td class='ar'>${x.matches.length && !x.done ? `<button class='btn sm p' data-fmok='${i}'>Record</button>` : x.done ? pill('Recorded', 'ok') : ''}</td></tr>`).join('')}</tbody></table></div>` : ''}`;
}

async function openInvoice(id) {
    if (!SC.feeitems) SC.feeitems = await attempt(() => api.get('/api/school/fees/items')) || {};
    const inv = await attempt(() => api.get('/api/school/fees/invoices/' + id));
    if (inv) openModal(invoiceModal(inv), true);
}

const feesChanged = () => { drop('invoices', 'debtors', 'payments', 'overview'); redrawSchool('sfees'); };

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-fopen]')) return openInvoice(x.dataset.fopen);
    if (x = t.closest('[data-freceipt]')) {
        const r = await attempt(() => api.get('/api/school/fees/receipts/' + x.dataset.freceipt));
        if (r) openModal(receiptModal(r));
        return;
    }
    if (t.closest('[data-print]')) return window.print();
    if (x = t.closest('[data-finvst]')) { TAB.invst = x.dataset.finvst; return redrawSchool('sfees'); }
    if (t.closest('[data-fgen]')) {
        const r = await attempt(() => api.post('/api/school/fees/generate', {}));
        if (r) { toast(`${r.created} new invoices, ${r.updated} updated`); feesChanged(); }
        return;
    }
    if (t.closest('[data-fnew]') || (x = t.closest('[data-fedit]'))) {
        await needDir();
        openModal(feeForm(x ? ((SC.feeitems || {}).items || []).find(i => i.id === x.dataset.fedit) : null));
        return;
    }
    if (x = t.closest('[data-fdel]')) {
        if (confirm(`Delete this fee? It is removed from every invoice this ${W('term')}.`) && await attempt(() => api.del('/api/school/fees/items/' + x.dataset.fdel), { success: 'Fee deleted' })) {
            closeModal(); drop('feeitems'); feesChanged();
        }
        return;
    }
    if (x = t.closest('[data-fdec]')) {
        const [id, ok] = x.dataset.fdec.split(':');
        if (await attempt(() => api.post(`/api/school/fees/lines/${id}/decide`, { approve: ok === '1' }), { success: ok === '1' ? 'Discount approved' : 'Discount rejected' })) feesChanged();
        return;
    }
    if (x = t.closest('[data-fline]')) {
        if (confirm('Remove this line from the invoice?') && await attempt(() => api.del('/api/school/fees/lines/' + x.dataset.fline), { success: 'Removed' })) {
            closeModal(); feesChanged();
        }
        return;
    }
    if (x = t.closest('[data-frev]')) {
        const reason = prompt('Why is this payment being reversed? (for the audit log)');
        if (reason && await attempt(() => api.post(`/api/school/fees/payments/${x.dataset.frev}/reverse`, { reason }), { success: 'Payment reversed' })) {
            closeModal(); feesChanged();
        }
        return;
    }
    if (t.closest('[data-fremind]')) {
        const ids = (SC.debtors || []).map(d => d.id);
        const r = await attempt(() => api.post('/api/school/fees/reminders', { invoice_ids: ids }));
        if (r) toast(`${r.sent} reminders sent${r.skipped ? `, ${r.skipped} families had no parent account` : ''}`);
        return;
    }
    if (t.closest('[data-fmatch]')) {
        TAB.stmt = $('#fstmt').value;
        const r = await attempt(() => api.post('/api/school/fees/match', { statement: TAB.stmt }));
        if (r) { SC.match = r; redrawSchool('sfees'); }
        return;
    }
    if (x = t.closest('[data-fmok]')) {
        const i = +x.dataset.fmok, row = SC.match[i], inv = $(`[data-fmsel='${i}']`).value;
        if (await attempt(() => api.post(`/api/school/fees/invoices/${inv}/payments`, { amount: row.amount, method: 'transfer', note: row.narration.slice(0, 180) }), { success: 'Payment recorded' })) {
            row.done = true; feesChanged();
        }
    }
});

document.addEventListener('keydown', e => {
    if (e.key === 'Enter' && e.target.matches('[data-fopen]')) openInvoice(e.target.dataset.fopen);
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-fpay]')) {
        e.preventDefault();
        const inv = await attempt(() => api.post(`/api/school/fees/invoices/${f.dataset.fpay}/payments`, formValues(f)), { success: 'Payment recorded' });
        if (inv) { openModal(invoiceModal(inv), true); feesChanged(); }
    } else if (f = e.target.closest('[data-fline-add]')) {
        e.preventDefault();
        const inv = await attempt(() => api.post(`/api/school/fees/invoices/${f.dataset.flineAdd}/lines`, formValues(f)), { success: 'Added' });
        if (inv) { openModal(invoiceModal(inv), true); feesChanged(); }
    } else if (f = e.target.closest('[data-fsave]')) {
        e.preventDefault();
        const v = formValues(f), [kind, val] = (v.applies || '').split(':');
        const body = { name: v.name, amount: v.amount, optional: v.optional, class_id: kind === 'class' ? val : null, section: kind === 'section' ? val : '',
            basis: v.basis || 'flat', course_id: v.basis === 'course' ? v.course_id : null, department: v.department || '', level: v.level || '' };
        const id = f.dataset.fsave;
        const r = await attempt(() => id ? api.put('/api/school/fees/items/' + id, body) : api.post('/api/school/fees/items', body));
        if (r) {
            const n = r.invoices_updated || 0;
            toast(n ? `Fee saved. ${plural(n, 'invoice')} updated, so parents see it now.` : body.optional ? 'Fee saved. Add it to the students who take it from their invoice.' : 'Fee saved. It goes on invoices when you create them.');
            closeModal(); drop('feeitems'); feesChanged();
        }
    }
});

document.addEventListener('input', e => {
    if (!e.target.matches('[data-finvq]')) return;
    TAB.invq = e.target.value;
    clearTimeout(e.target._t);
    e.target._t = setTimeout(() => { redrawSchool('sfees'); const s = $('[data-finvq]'); if (s) { s.focus(); s.setSelectionRange(s.value.length, s.value.length); } }, 250);
});

document.addEventListener('change', e => {
    const b = e.target.closest('[data-fbasis]');
    if (!b) return;
    const box = b.closest('form').querySelector('[data-fcourse]');
    if (box) box.hidden = b.value !== 'course';
});
