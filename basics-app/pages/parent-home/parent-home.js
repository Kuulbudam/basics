// ======================================================================
// parent-home.js
// The parent's side: each child's fees (with online payment), attendance,
// Basics progress and report cards, and an assistant that answers questions
// from those figures. Pages: phome (home), pfees (fees), pres (report cards).
// ======================================================================

const parentData = page => load('parent', '/api/school/parent', page);

pages.phome = () => {
    const d = parentData('phome');
    const title = `${greeting()}, ${E(greetName(ME.name))}`;
    if (!d) return loading(title);
    if (d.error) return failed(title, d);
    const ans = SC.parentAnswer;
    return pageHeader(title, E(d.school)) + (d.children.length ? `<div class='pkids'>${d.children.map(k => {
        const inv = k.invoice, a = k.attendance, u = k.academics;
        if (u) return `<div class='card pkid'><div class='pkid-h'><span class='sst-av'>${E(initialsOf(k.name))}</span><div><b>${E(k.name)}</b><div class='sub'>${E(u.department || 'No department yet')}${u.level ? ' · ' + E(u.level) + ' level' : ''} · ${E(k.term)}</div></div></div>
<div class='pkid-s'><div><span class='sub'>Fees balance</span><b>${inv ? money(inv.balance) : '—'}</b></div><div><span class='sub'>CGPA</span><b>${gp(u.cgpa)}</b></div><div><span class='sub'>Last GPA</span><b>${gp(u.last_gpa)}</b></div></div>
${u.cgpa != null ? `<p class='sub' style='margin:10px 0 0'>${E(u.degree_class)} so far · ${E(u.standing)}${u.carryovers ? ' · ' + plural(u.carryovers, 'carryover') : ''}</p>` : ''}
<div class='sform-foot'>${inv && inv.balance > 0 ? `<button class='btn p' data-v='pfees'>Pay fees</button>` : inv ? pill('Fees paid', 'ok') : ''}<button class='btn' data-v='pres'>Results</button></div></div>`;
        return `<div class='card pkid'><div class='pkid-h'><span class='sst-av'>${E(initialsOf(k.name))}</span><div><b>${E(k.name)}</b><div class='sub'>${E(k.class_name || 'No class yet')} · ${E(k.term)}</div></div></div>
<div class='pkid-s'><div><span class='sub'>Fees balance</span><b>${inv ? money(inv.balance) : '—'}</b></div><div><span class='sub'>Attendance</span><b>${a.rate == null ? '—' : a.rate + '%'}</b></div><div><span class='sub'>Basics mastered</span><b>${k.basics.mastered}</b></div></div>
<div class='sform-foot'>${inv && inv.balance > 0 ? `<button class='btn p' data-v='pfees'>Pay fees</button>` : inv ? pill('Fees paid', 'ok') : ''}${k.report_terms.length ? `<button class='btn' data-pcard='${k.id}:${k.report_terms[0].id}'>Latest report card</button>` : ''}</div></div>`;
    }).join('')}</div>` : `<div class='card'>${empty(d.institution === 'university' ? 'No student is linked to your account yet. Please contact the registry.' : 'No children are linked to your account yet. Please contact the school office.')}</div>`) +
        `<div class='card pask'><b>${d.institution === 'university' ? 'Ask about your student' : 'Ask about your child'}</b><p class='sub'>${d.institution === 'university' ? 'For example: How much do I owe? What is the CGPA? Any carryovers?' : "For example: How much do I owe? How is Ada's attendance?"}</p><form data-pask class='row' style='gap:8px'><input class='ssearch' name='q' placeholder='Type your question' aria-label='Your question' style='flex:1'><button class='btn p' type='submit'>Ask</button></form>${ans ? `<p class='pask-a'>${E(ans.answer)}</p>${ans.ai ? `<p class='sub'>Answered by AI from the school's records. For anything important, contact the school office.</p>` : ''}` : ''}</div>`;
};

pages.pfees = () => {
    const d = parentData('pfees');
    if (!d) return loading('Fees');
    if (d.error) return failed('Fees', d);
    return pageHeader('Fees', d.online_payment ? 'Pay securely by card or bank transfer through Paystack.' : 'Online payment is not switched on yet. Pay at the bursary and you will get a receipt here.') +
        (d.children.map(k => {
            const inv = k.invoice;
            if (!inv) return `<div class='card'><b>${E(k.name)}</b>${empty('No invoice for this term yet.')}</div>`;
            return `<div class='card pfee'><div class='row' style='justify-content:space-between;flex-wrap:wrap;gap:8px'><div><b>${E(k.name)}</b><div class='sub'>${E(k.term)} · ${E(inv.number)}</div></div>${pill({ unpaid: 'Unpaid', part: 'Part paid', paid: 'Paid', void: 'Void' }[inv.status], toneOf(inv.status))}</div>
${inv.lines.filter(l => l.status === 'active').map(l => `<div class='sline'><span>${l.kind === 'discount' ? 'Discount: ' : ''}${E(l.label)}</span><span>${l.kind === 'discount' ? '−' : ''}${money(l.amount)}</span></div>`).join('')}
<div class='sline tot'><span>Paid so far</span><b>${money(inv.paid)}</b></div><div class='sline tot'><span>Balance</span><b>${money(inv.balance)}</b></div>
${inv.balance > 0 && d.online_payment ? `<form class='row pfee-pay' data-ppay='${inv.id}' style='gap:8px;margin-top:12px;flex-wrap:wrap'><label class='fl' style='margin:0'>Amount to pay (₦)<input type='number' name='amount' min='100' step='any' max='${inv.balance}' value='${inv.balance}'></label><button class='btn p' type='submit'>Pay now</button></form>` : ''}
${inv.payments.filter(p => p.status === 'success').length ? `<h3 class='sfh'>Receipts</h3>${inv.payments.filter(p => p.status === 'success').map(p => `<div class='sline'><span>${fmtDay(p.paid_at)} · ${E(p.method)}</span><span><b>${money(p.amount)}</b> <button class='btn sm' data-freceipt='${p.id}'>Receipt</button></span></div>`).join('')}` : ''}</div>`;
        }).join('') || `<div class='card'>${empty('No children are linked to your account yet.')}</div>`);
};

pages.pres = () => {
    const d = parentData('pres');
    const uni = UNI();
    if (!d) return loading(uni ? 'Results' : 'Report cards');
    if (d.error) return failed(uni ? 'Results' : 'Report cards', d);
    if (uni) {
        const kid = TAB.pkid && d.children.find(k => k.id === TAB.pkid) ? TAB.pkid : (d.children[0] || {}).id;
        if (!kid) return pageHeader('Results') + `<div class='card'>${empty('No student is linked to your account yet.')}</div>`;
        const a = load('pacad:' + kid, '/api/school/uni/me?student_id=' + kid, 'pres');
        const pick = d.children.length > 1 ? tabsBar('pkid', d.children.map(k => [k.id, k.name]), kid) : '';
        return pageHeader('Results', 'Released after Senate approves them.') + pick + (!a ? loading('', '') : a.error ? empty(a.error) : academicsHtml(a, false));
    }
    return pageHeader('Report cards', 'Published by the school at the end of each term.') + `<div class='pkids'>${d.children.map(k => `<div class='card'><b>${E(k.name)}</b><div class='sub'>${E(k.class_name)}</div>${k.report_terms.length ? k.report_terms.map(t => `<div class='sline'><span>${E(t.label)}</span><button class='btn sm' data-pcard='${k.id}:${t.id}'>Open</button></div>`).join('') : empty('No report card published yet.')}</div>`).join('')}</div>`;
};

// Returning from Paystack: ?paid=<reference> confirms the payment.
async function checkReturnedPayment() {
    const ref = new URLSearchParams(location.search).get('paid');
    if (!ref || !ME || !['parent', 'student'].includes(ME.role)) return;
    history.replaceState(null, '', location.pathname);
    const p = await attempt(() => api.get('/api/school/pay/verify/' + encodeURIComponent(ref)));
    if (p) toast(p.status === 'success' ? `Payment received. Receipt ${p.receipt_no}.` : p.status === 'pending' ? 'Your payment is still being confirmed. Check back in a few minutes.' : 'The payment did not go through.');
    drop('parent', 'myfees');
    if (ME.role === 'student' && currentPage !== 'myfees') showPage('myfees');
    else redrawSchool(currentPage);
}

document.addEventListener('click', async e => {
    const x = e.target.closest('[data-pcard]');
    if (!x) return;
    const [kid, term] = x.dataset.pcard.split(':');
    const c = await attempt(() => api.get(`/api/school/report-cards/${kid}?term_id=${term}`));
    if (c) openModal(reportCardHtml(c, false), true);
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-pask]')) {
        e.preventDefault();
        const q = formValues(f).q.trim();
        if (!q) return;
        f.querySelector('button').disabled = true;
        const r = await attempt(() => api.post('/api/school/parent/ask', { question: q }));
        if (r) SC.parentAnswer = r;
        redrawSchool('phome');
    } else if (f = e.target.closest('[data-ppay]')) {
        e.preventDefault();
        f.querySelector('button').disabled = true;
        const r = await attempt(() => api.post('/api/school/pay/start', { invoice_id: f.dataset.ppay, amount: formValues(f).amount }));
        if (r && r.authorization_url) location.href = r.authorization_url;
        else f.querySelector('button').disabled = false;
    }
});
