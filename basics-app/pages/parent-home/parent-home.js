// ======================================================================
// parent-home.js
// The parent's side: each child's fees (with online payment), attendance,
// Basics progress and report cards, and an assistant that answers questions
// from those figures. Pages: phome (home), pfees (fees), pres (report cards).
// ======================================================================

const parentData = page => load('parent', '/api/school/parent', page);

// One child: the numbers a parent checks first, then recent marks and results.
function childCard(k) {
    const inv = k.invoice, a = k.attendance, u = k.academics, w = k.work || { total: 0, done: 0, recent: [] }, pr = k.practice || { count: 0 };
    const tile = (label, big, sub, tone) => `<div class='pk-t${tone ? ' ' + tone : ''}'><span class='sub'>${label}</span><b>${big}</b><span class='sub'>${sub}</span></div>`;
    const fees = !inv ? tile('Fees', '—', `No invoice this ${W('term')} yet`)
        : inv.balance > 0 ? tile('Fees balance', money(inv.balance), inv.paid > 0 ? `${money(inv.paid)} paid so far` : 'Nothing paid yet', 'warn')
            : tile('Fees', 'Paid', `${money(inv.paid)} this ${W('term')}`, 'good');
    const att = u ? tile('CGPA', gp(u.cgpa), u.last_gpa != null ? `Last GPA ${gp(u.last_gpa)}` : 'No results yet')
        : tile('Attendance', a.rate == null ? '—' : a.rate + '%', a.days ? `${a.present + a.late} of ${a.days} days${a.absent ? ` · ${a.absent} absent` : ''}${a.late ? ` · ${a.late} late` : ''}` : 'Not marked yet', a.rate != null && a.rate < 75 ? 'warn' : '');
    const work = tile('Assignments', w.total ? `${w.done}/${w.total}` : '—', w.total ? `${w.average != null ? `Average ${w.average}%` : 'None marked yet'}${w.overdue ? ` · ${w.overdue} overdue` : ''}` : 'None set yet', w.overdue ? 'warn' : '');
    const basics = tile('Basics mastered', String(k.basics.mastered), k.basics.started ? `of ${k.basics.started} started` : 'None started yet');
    const marks = w.recent.length ? w.recent.map(m => `<div class='sline'><span><b>${E(m.course)}</b> ${E(m.title.startsWith(m.course) ? m.title.slice(m.course.length).trim() : m.title)} <span class='sub'>${fmtDay(m.at)}</span></span>${pill(m.percent + '%', m.percent >= 70 ? 'ok' : m.percent >= 50 ? 'n' : 'bad')}</div>`).join('') : `<p class='sub'>No marked work yet.</p>`;
    const card = k.latest_card;
    const results = u ? `<div class='sline'><span>Standing</span><b>${E(u.standing || '—')}</b></div><div class='sline'><span>Class of degree so far</span><b>${E(u.degree_class || '—')}</b></div><div class='sline'><span>Carryovers</span><b>${u.carryovers}</b></div>`
        : card ? `<div class='sline'><span>${E(card.term)} average</span><b>${card.average ?? '—'}</b></div>${card.position ? `<div class='sline'><span>Position in ${W('class')}</span><b>${E(card.position)}${card.out_of ? ` of ${card.out_of}` : ''}</b></div>` : ''}${card.total != null ? `<div class='sline'><span>Total score</span><b>${card.total}</b></div>` : ''}`
            : `<p class='sub'>No report card published yet.</p>`;
    const prep = pr.count ? `<div class='sline'><span>Exam prep</span><b>${plural(pr.count, 'practice')}${pr.last && pr.last.percent != null ? ` · last ${pr.last.percent}%` : ''}</b></div>` : `<div class='sline'><span>Exam prep</span><span class='sub'>Not tried yet</span></div>`;
    return `<section class='card pkid'><div class='pkid-h'><span class='sst-av'>${E(initialsOf(k.name))}</span><div class='pkid-n'><b>${E(k.name)}</b><div class='sub'>${u ? `${E(u.department || 'No department yet')}${u.level ? ' · ' + E(u.level) + ' level' : ''}` : E(k.class_name || `No ${W('class')} yet`)} · ${E(k.term)}</div></div>
<div class='pkid-a'>${inv && inv.balance > 0 ? `<button class='btn p sm' data-v='pfees'>Pay fees</button>` : ''}${u ? `<button class='btn sm' data-v='pres'>Results</button>` : k.report_terms.length ? `<button class='btn sm' data-pcard='${k.id}:${k.report_terms[0].id}'>Latest report card</button>` : ''}</div></div>
<div class='pk-ts'>${fees}${att}${work}${basics}</div>
<div class='pk-2'><div><h3 class='pk-h'>Recent marks</h3>${marks}</div><div><h3 class='pk-h'>${u ? 'Results' : 'Report card'}</h3>${results}${prep}</div></div></section>`;
}

pages.phome = () => {
    const d = parentData('phome');
    const title = `${greeting()}, ${E(greetName(ME.name))}`;
    if (!d) return loading(title);
    if (d.error) return failed(title, d);
    const ans = SC.parentAnswer;
    return pageHeader(title, E(d.school)) + (d.children.length ? `<div class='pkids'>${d.children.map(childCard).join('')}</div>`
        : `<div class='card'>${empty(d.institution === 'university' ? 'No student is linked to your account yet. Please contact the registry.' : 'No children are linked to your account yet. Please contact the school office.')}</div>`) +
        `<div class='card pask'><b>${d.institution === 'university' ? 'Ask about your student' : 'Ask about your child'}</b><p class='sub'>${d.institution === 'university' ? 'For example: How much do I owe? What is the CGPA? Any carryovers?' : "For example: How much do I owe? How is Ada's attendance?"}</p><form data-pask class='row' style='gap:8px'><input class='ssearch' name='q' placeholder='Type your question' aria-label='Your question' style='flex:1'><button class='btn p' type='submit'>Ask</button></form>${ans ? `<p class='pask-a'>${E(ans.answer)}</p>${ans.ai ? `<p class='sub'>Answered by AI from the school's records. For anything important, contact the school office.</p>` : ''}` : ''}</div>`;
};

pages.pfees = () => {
    const d = parentData('pfees');
    if (!d) return loading('Fees');
    if (d.error) return failed('Fees', d);
    return pageHeader('Fees', `Each child's invoice for this ${W('term')}, what has been paid, and your receipts.`) +
        `<div class='mf'>` + (d.children.map(k => {
            const inv = k.invoice;
            if (!inv) return `<section class='card mf-card'><div class='mf-who'>${E(k.name)}</div>${empty(`No invoice for this ${W('term')} yet.`)}</section>`;
            return feeCard({ ...inv, term: k.term, current: true }, d.online_payment, k.name);
        }).join('') || `<div class='card'>${empty('No children are linked to your account yet.')}</div>`) + `</div>`;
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
