// ======================================================================
// student-school.js
// A student's own school pages: fees (pay online), results (secondary report
// cards with class position) and exam prep (WAEC/NECO/JAMB and the school's
// past questions, practice, review and Basics). Also the staff Question bank.
// Pages: myfees, mres, prep, qbank.
// ======================================================================

// ---------------------------------------------------------------- fees
pages.myfees = () => {
    const head = pageHeader('Fees', `Your invoices for each ${W('term')}, what you have paid and your receipts.`);
    const d = load('myfees', '/api/school/my-fees', 'myfees');
    if (!d) return loading('Fees');
    if (d.error) return head + empty(d.error);
    if (!d.invoices.length) return head + `<div class='card'>${empty(`No invoice yet. The bursary creates invoices once the ${W('term')}'s fees are set.`)}</div>`;
    return head + `<div class='mf'>${d.invoices.map(inv => feeCard(inv, d.online)).join('')}</div>`;
};

// Also used on the parent's Fees page (who = the child's name).
function feeCard(inv, online, who) {
    const lines = inv.lines.filter(l => l.status === 'active');
    return `<section class='card mf-card'>
<div class='mf-top'><div>${who ? `<div class='mf-who'>${E(who)}</div>` : ''}<div class='sub'>${E(inv.term)}${inv.current ? ' · current' : ''}</div><h2>${inv.balance > 0 ? money(inv.balance) + ' to pay' : 'Fully paid'}</h2><div class='sub'>Invoice ${E(inv.number)}</div></div>${pill({ unpaid: 'Unpaid', part: 'Part paid', paid: 'Paid' }[inv.status] || inv.status, toneOf(inv.status))}</div>
<table class='tb mf-lines'><tbody>${lines.map(l => `<tr><td>${E(l.label)}</td><td class='nr'>${l.kind === 'discount' ? '−' : ''}${money(l.amount)}</td></tr>`).join('')}
<tr class='mf-sum'><td>Total due</td><td class='nr'>${money(inv.due)}</td></tr><tr><td>Paid</td><td class='nr'>${money(inv.paid)}</td></tr><tr class='mf-sum'><td>Balance</td><td class='nr'>${money(inv.balance)}</td></tr></tbody></table>
${inv.balance > 0 ? (online ? `<form class='mf-pay' data-mfpay='${inv.id}'><label class='fl'><span class='fl-l'>Amount to pay</span><span class='mf-amt'><span>₦</span><input type='number' name='amount' min='100' step='any' max='${inv.balance}' value='${inv.balance}' required inputmode='decimal'></span></label><button class='btn p' type='submit'>Pay online</button></form><p class='sub'>You can pay part now and the rest later. You'll finish on Paystack's secure page by card, bank transfer or USSD, then come back here with your receipt.</p>`
        : `<p class='sub'>Online payment is not switched on for your ${W('school')} yet. Pay at the bursary and your receipt will show here.</p>`) : ''}
${inv.payments.filter(p => p.status !== 'failed').length ? `<h3 class='mf-h'>Payments</h3><div class='mf-pays'>${inv.payments.map(p => `<div class='mf-p'><div><b>${money(p.amount)}</b> <span class='sub'>${E(p.method === 'paystack' ? 'Online' : p.method)} · ${fmtDay(p.paid_at || p.created_at)}</span></div>${p.status === 'success' ? `<button class='btn sm' data-freceipt='${p.id}'>Receipt ${E(p.receipt_no || '')}</button>` : pill(p.status === 'pending' ? 'Confirming' : p.status, toneOf(p.status))}</div>`).join('')}</div>` : ''}
</section>`;
}

// ---------------------------------------------------------------- results (secondary)
pages.mres = () => {
    const head = pageHeader('Results', `Your published report cards, with your position in your ${W('class')}.`);
    const d = load('mres', `/api/school/report-cards/${ME.id}/terms`, 'mres');
    if (!d) return loading('Results');
    if (d.error) return head + empty(d.error);
    if (!d.length) return head + `<div class='card'>${empty(`No report card yet. It shows here once your ${W('school')} publishes the ${W('term')}'s results.`)}</div>`;
    return head + `<div class='mr-list'>${d.map((t, i) => `<button class='card mr-term' data-mrcard='${t.id}'><span><b>${E(t.label)}</b><span class='sub'>${i === 0 ? 'Latest report card' : 'Report card'}</span></span>${icon('right', 18)}</button>`).join('')}</div>`;
};

// ---------------------------------------------------------------- exam prep
const PREP = { tab: 'exam', f: {}, attempt: null, answers: {}, result: null };

pages.prep = () => {
    const head = pageHeader('Exam prep', 'Practise past questions. Objective answers are marked at once, and Basics are built on what you miss.')
        + tabsBar('prep', [['exam', 'WAEC · NECO · JAMB'], ['school', `${UNI() ? 'University' : 'School'} past questions`], ['mine', 'My practice']], TAB.prep || 'exam');
    if (PREP.result) return pageHeader(E(PREP.result.title), 'Your answers, the correct ones, and what to study next.') + practiceResult(PREP.result);
    if (PREP.attempt) return pageHeader(E(PREP.attempt.title), `${plural(PREP.attempt.questions.length, 'question')}. Take your time; nothing is marked until you submit.`) + practiceRunner(PREP.attempt);
    const tab = TAB.prep || 'exam';
    if (tab === 'mine') {
        const d = load('practice', '/api/school/practice', 'prep');
        if (!d) return head + loading('', '');
        return head + `<div class='card stable'>${d.length ? `<table class='tb'><thead><tr><th>Practice</th><th>When</th><th class='nr'>Objective score</th><th>Basics</th></tr></thead><tbody>${d.map(p => `<tr class='sclick' data-prepopen='${p.id}' tabindex='0'><td><b>${E(p.title)}</b></td><td>${fmtDay(p.submitted_at)}</td><td class='nr'>${p.percent == null ? '<span class=sub>Theory only</span>' : p.percent + '%'}</td><td>${basicsPill(p.basics)}</td></tr>`).join('')}</tbody></table>` : empty('No practice yet. Pick a subject and start one.')}</div>`;
    }
    const d = load('bank:' + tab, '/api/school/bank?bank=' + tab, 'prep');
    if (!d) return head + loading('', '');
    if (d.error) return head + empty(d.error);
    const f = PREP.f[tab] || (PREP.f[tab] = {});
    const subjects = d.facets.subject, years = d.facets.year, sessions = d.facets.session;
    if (!subjects.length) return head + `<div class='card'>${empty(tab === 'exam' ? 'No exam questions yet. Your teachers add WAEC, NECO and JAMB past questions here.' : 'No past questions from your courses yet.')}</div>`;
    const sel = (key, label, list, all, fmt = x => x) => `<label class='fl'>${label}<select data-prepf='${tab}:${key}'><option value=''>${all}</option>${list.map(([v, n]) => `<option value='${E(v)}'${f[key] === v ? ' selected' : ''}>${E(fmt(v))} (${n})</option>`).join('')}</select></label>`;
    return head + `<div class='card prep-pick'><div class='sgrid'>
${sel('subject', 'Subject', subjects, 'Choose a subject')}
${tab === 'exam' ? sel('exam', 'Exam', d.facets.exam, 'Any exam') : sessions.length ? sel('session', 'Session', sessions, 'Any session') : ''}
${years.length ? sel('year', 'Year', years, 'Any year') : ''}
<label class='fl'>Questions<select data-prepf='${tab}:count'>${[10, 20, 30, 40, 60].map(n => `<option${String(f.count || 20) === String(n) ? ' selected' : ''}>${n}</option>`).join('')}</select></label></div>
<div class='sform-foot'><button class='btn p' data-prepgo='${tab}'${f.subject ? '' : ' disabled'}>Start practice</button><span class='sub'>${f.subject ? '' : 'Choose a subject to begin.'}</span></div></div>
<h3 class='prep-h'>Subjects</h3><div class='prep-subj'>${subjects.map(([s, n]) => `<button class='card prep-s${f.subject === s ? ' on' : ''}' data-prepsubj='${tab}:${E(s)}'><b>${E(s)}</b><span class='sub'>${plural(n, 'question')}</span></button>`).join('')}</div>`;
};

const basicsPill = b => b.status === 'ready' ? (b.units ? pill(plural(b.units, 'Basic'), 'ok') : pill('Nothing to fix', 'ok'))
    : b.status === 'processing' ? pill('Building', 'wait') : b.status === 'failed' ? pill('Failed', 'bad') : `<span class='sub'>None</span>`;

function practiceRunner(a) {
    return `<form class='prep-run' data-prepsubmit='${a.id}'>${a.questions.map((q, i) => `<section class='card prep-q'><div class='prep-n'>${i + 1}</div><div class='prep-body'>
<p class='prep-text'>${E(q.body)}</p>${q.year || q.exam ? `<div class='sub'>${[q.exam, q.year].filter(Boolean).map(E).join(' ')}</div>` : ''}
${q.kind === 'mcq' ? `<div class='prep-opts'>${q.options.map((o, k) => `<label class='prep-o'><input type='radio' name='${q.id}' value='${k}'${String(PREP.answers[q.id]) === String(k) ? ' checked' : ''}><span class='prep-l'>${'ABCDEF'[k]}</span><span>${E(o)}</span></label>`).join('')}</div>`
        : `<textarea class='ans' name='${q.id}' rows='5' placeholder='Write your answer'>${E(PREP.answers[q.id] || '')}</textarea>`}</div></section>`).join('')}
<div class='sform-foot prep-foot'><button class='btn p' type='submit'>Submit answers</button><button class='btn' type='button' data-prepquit>Leave without submitting</button></div></form>`;
}

function practiceResult(r) {
    const right = r.review.filter(x => x.kind === 'mcq' && x.correct).length, objective = r.review.filter(x => x.kind === 'mcq').length;
    const b = r.basics;
    return `<div class='prep-score'>
<div class='card kpi'><div class='sub'>Objective</div><div class='big'>${objective ? `${right}/${objective}` : '–'}</div><div class='sub'>${r.percent == null ? 'No objective questions' : r.percent + '%'}</div></div>
<div class='card kpi'><div class='sub'>Theory</div><div class='big'>${r.theory}</div><div class='sub'>Compare with the model answers below</div></div>
<div class='card kpi prep-basics'><div class='sub'>Basics</div><div class='big'>${b.status === 'ready' ? b.units : b.status === 'processing' ? '…' : '–'}</div><div class='sub'>${b.status === 'ready' ? (b.units ? 'Built on what you missed.' : 'Nothing to fix. Well done.') : b.status === 'processing' ? 'Being built from your answers…' : b.status === 'failed' ? E(b.error || 'Could not be built.') : 'Answer at least one question to get Basics.'}</div>${b.status === 'ready' && b.units ? `<button class='btn p sm' data-v='basics'>Open Basics</button>` : ''}</div></div>
<div class='prep-review'>${r.review.map((q, i) => `<section class='card prep-q ${q.kind === 'mcq' ? (q.correct ? 'ok' : 'bad') : ''}'><div class='prep-n'>${i + 1}</div><div class='prep-body'><p class='prep-text'>${E(q.body)}</p>
${q.kind === 'mcq' ? `<div class='prep-opts'>${q.options.map((o, k) => `<div class='prep-o ${k === q.answer ? 'right' : k === q.chosen ? 'wrong' : ''}'><span class='prep-l'>${'ABCDEF'[k]}</span><span>${E(o)}</span>${k === q.answer ? `<span class='sub'>Correct</span>` : k === q.chosen ? `<span class='sub'>Your answer</span>` : ''}</div>`).join('')}</div>${q.chosen == null ? `<p class='sub'>Not answered.</p>` : ''}`
        : `<div class='prep-two'><div><div class='sub'>Your answer</div><p>${q.given ? E(q.given) : '<span class=sub>Not answered.</span>'}</p></div><div><div class='sub'>Model answer</div><p>${q.model ? E(q.model) : '<span class=sub>No model answer was given.</span>'}</p></div></div>`}
${q.explanation ? `<p class='prep-ex'><b>Why:</b> ${E(q.explanation)}</p>` : ''}</div></section>`).join('')}</div>
<div class='sform-foot'><button class='btn p' data-prepdone>Back to exam prep</button></div>`;
}

let prepPoll = null;
function pollBasics(id) {
    clearTimeout(prepPoll);
    prepPoll = setTimeout(async () => {
        if (currentPage !== 'prep' || !PREP.result || PREP.result.id !== id) return;
        const r = await api.get('/api/school/practice/' + id).catch(() => null);
        if (!r) return;
        PREP.result = r;
        if (r.basics.status === 'processing') pollBasics(id);
        redrawSchool('prep');
    }, 3000);
}

// ---------------------------------------------------------------- question bank (staff)
const QB = { f: { bank: 'school' } };

pages.qbank = () => {
    const f = QB.f, qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
    const d = load('qbank:' + qs, '/api/school/bank?' + qs, 'qbank');
    const head = pageHeader('Question bank', `Past exam questions students practise with: your ${UNI() ? 'university' : 'school'}'s own papers by ${UNI() ? 'course' : W('class')} and session, and WAEC, NECO and JAMB questions for exam prep.`,
        `<button class='btn' data-qbimp>Import CSV</button> <button class='btn p' data-qbnew>${icon('plus', 16)} Add question</button>`)
        + tabsBar('qbbank', [['school', `${UNI() ? 'University' : 'School'} past questions`], ['exam', 'WAEC · NECO · JAMB']], f.bank);
    if (!d) return head + loading('', '');
    if (d.error) return head + empty(d.error);
    QB.last = d;
    const opt = (key, label, list, all) => `<select class='ssearch' data-qbf='${key}' aria-label='${label}'><option value=''>${all}</option>${list.map(([v, n]) => `<option value='${E(v)}'${f[key] === v ? ' selected' : ''}>${E(v)} (${n})</option>`).join('')}</select>`;
    return head + `<div class='sbar qb-bar'>${opt('subject', 'Subject', d.facets.subject, 'All subjects')}${f.bank === 'exam' ? opt('exam', 'Exam', d.facets.exam, 'All exams') : opt('session', 'Session', d.facets.session, 'All sessions')}${opt('year', 'Year', d.facets.year, 'All years')}<span class='sub'>${plural(d.total, 'question')}</span></div>
<div class='qb-list'>${d.questions.length ? d.questions.map(q => `<button class='card qb-q' data-qbopen='${q.id}'><div class='qb-meta'>${pill(q.kind === 'mcq' ? 'Objective' : 'Theory', 'n')} <b>${E(q.subject)}</b> <span class='sub'>${[q.exam, q.year, q.session, q.class_name, q.course].filter(Boolean).map(E).join(' · ')}</span></div><p>${E(q.body.length > 220 ? q.body.slice(0, 220) + '…' : q.body)}</p>${q.kind === 'mcq' ? `<div class='sub'>Answer: ${'ABCDEF'[+q.answer] || '?'}. ${E(q.options[+q.answer] || '')}</div>` : ''}</button>`).join('')
        : `<div class='card'>${empty(f.bank === 'exam' ? 'No exam prep questions yet. Add WAEC, NECO or JAMB questions one by one or import a CSV.' : 'No past questions yet. Add questions from past exams, by session and ' + (UNI() ? 'course.' : W('class') + '.'))}</div>`}</div>`;
};

function questionForm(q) {
    const d = QB.last || { classes: [], courses: [], exams: ['WAEC', 'NECO', 'JAMB'] }, bank = q ? q.bank : QB.f.bank, kind = q ? q.kind : 'mcq';
    const opts = q && q.kind === 'mcq' ? q.options : ['', '', '', ''];
    return `<h2>${q ? 'Edit question' : 'Add a question'}</h2><form class='sform' data-qbsave='${q ? q.id : ''}'><div class='sgrid'>
<label class='fl'>Bank<select name='bank' data-qbbank><option value='school'${bank === 'school' ? ' selected' : ''}>${UNI() ? 'University' : 'School'} past questions</option><option value='exam'${bank === 'exam' ? ' selected' : ''}>WAEC · NECO · JAMB</option></select></label>
<label class='fl' data-qbexam${bank === 'exam' ? '' : ' hidden'}>Exam<select name='exam'>${d.exams.map(x => `<option${q && q.exam === x ? ' selected' : ''}>${x}</option>`).join('')}</select></label>
${fieldHtml({ key: 'subject', label: UNI() ? 'Subject or course name' : 'Subject', required: true }, q ? q.subject : '')}
${fieldHtml({ key: 'year', label: 'Year (e.g. 2019)' }, q ? q.year : '')}
<label class='fl' data-qbschool${bank === 'school' ? '' : ' hidden'}><span class='fl-l'>Session <span class='opt'>optional</span></span><input name='session' value='${E(q ? q.session : '')}' placeholder='2025/2026'></label>
${UNI() ? `<label class='fl' data-qbschool${bank === 'school' ? '' : ' hidden'}><span class='fl-l'>Course <span class='opt'>optional</span></span><select name='course_id'><option value=''>Any</option>${d.courses.map(c => `<option value='${c.id}'${q && q.course_id === c.id ? ' selected' : ''}>${E(c.code)} · ${E(c.title)}</option>`).join('')}</select></label>`
        : `<label class='fl' data-qbschool${bank === 'school' ? '' : ' hidden'}><span class='fl-l'>${W('Class')} <span class='opt'>optional</span></span><select name='class_id'><option value=''>Any</option>${d.classes.map(c => `<option value='${c.id}'${q && q.class_id === c.id ? ' selected' : ''}>${E(c.name)}</option>`).join('')}</select></label>`}
<label class='fl'>Type<select name='kind' data-qbkind><option value='mcq'${kind === 'mcq' ? ' selected' : ''}>Objective (options)</option><option value='theory'${kind === 'theory' ? ' selected' : ''}>Theory</option></select></label>
${fieldHtml({ key: 'marks', label: 'Marks', type: 'number' }, q ? q.marks : 1)}</div>
<label class='fl fw'>Question<textarea class='ans' name='body' required>${E(q ? q.body : '')}</textarea></label>
<div data-qbmcq${kind === 'mcq' ? '' : ' hidden'}><div class='sgrid'>${[0, 1, 2, 3, 4].map(k => `<label class='fl'><span class='fl-l'>Option ${'ABCDE'[k]}${k > 1 ? " <span class='opt'>optional</span></span>" : ''}<input name='opt${k}' value='${E(opts[k] || '')}'></label>`).join('')}
<label class='fl'>Correct option<select name='answer_mcq'>${'ABCDE'.split('').map((l, k) => `<option value='${k}'${q && q.kind === 'mcq' && +q.answer === k ? ' selected' : ''}>${l}</option>`).join('')}</select></label></div></div>
<label class='fl fw' data-qbtheory${kind === 'theory' ? '' : ' hidden'}><span class='fl-l'>Model answer <span class='opt'>optional, shown after practice</span></span><textarea class='ans' name='answer_theory'>${E(q && q.kind === 'theory' ? q.answer : '')}</textarea></label>
<label class='fl fw'><span class='fl-l'>Explanation <span class='opt'>optional, shown after practice</span></span><textarea class='ans' name='explanation'>${E(q ? q.explanation : '')}</textarea></label>
<div class='sform-foot'><button class='btn p' type='submit'>Save question</button>${q ? `<button class='btn danger' type='button' data-qbdel='${q.id}'>Delete</button>` : ''}</div></form>`;
}

const importForm = () => `<h2>Import questions from a CSV</h2><p class='sub'>One question per row. Columns: <b>bank</b> (school or exam), <b>exam</b> (WAEC, NECO, JAMB), <b>subject</b>, <b>year</b>, <b>session</b>, <b>${UNI() ? 'course' : 'class'}</b>, <b>type</b> (objective or theory), <b>question</b>, <b>a</b>, <b>b</b>, <b>c</b>, <b>d</b>, <b>answer</b> (a letter, or the model answer for theory), <b>explanation</b>, <b>marks</b>. Only subject and question are required. Only add papers your ${W('school')} has the right to use.</p>
<form class='sform' data-qbimport><input type='file' accept='.csv,text/csv' data-qbfile><textarea class='ans' name='csv' rows='8' placeholder='subject,exam,bank,year,question,a,b,c,d,answer\nPhysics,WAEC,exam,2019,The SI unit of force is,Joule,Newton,Watt,Pascal,b'></textarea><div class='sform-foot'><button class='btn p' type='submit'>Import</button></div></form>`;

// ---------------------------------------------------------------- events
document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-mrcard]')) {
        const c = await attempt(() => api.get(`/api/school/report-cards/${ME.id}?term_id=${x.dataset.mrcard}`));
        if (c) openModal(reportCardHtml(c, false), true);
        return;
    }
    if (x = t.closest('[data-prepsubj]')) {
        const [tab, s] = x.dataset.prepsubj.split(/:(.*)/s);
        PREP.f[tab] = { ...(PREP.f[tab] || {}), subject: s };
        redrawSchool('prep');
        return;
    }
    if (x = t.closest('[data-prepgo]')) {
        const tab = x.dataset.prepgo, f = PREP.f[tab] || {};
        const a = await attempt(() => api.post('/api/school/practice', { bank: tab, ...f, count: +(f.count || 20) }));
        if (a) { PREP.attempt = a; PREP.answers = {}; scrollTo(0, 0); redrawSchool('prep'); }
        return;
    }
    if (t.closest('[data-prepquit]')) {
        if (confirm('Leave this practice? Your answers will not be saved.')) { PREP.attempt = null; redrawSchool('prep'); }
        return;
    }
    if (t.closest('[data-prepdone]')) { PREP.result = null; drop('practice'); redrawSchool('prep'); return; }
    if (x = t.closest('[data-prepopen]')) {
        const r = await attempt(() => api.get('/api/school/practice/' + x.dataset.prepopen));
        if (r) { PREP.result = r; redrawSchool('prep'); if (r.basics.status === 'processing') pollBasics(r.id); }
        return;
    }
    if (currentPage !== 'qbank') return;
    if (t.closest('[data-qbnew]')) { openModal(questionForm(null), true); return; }
    if (t.closest('[data-qbimp]')) { openModal(importForm(), true); return; }
    if (x = t.closest('[data-qbopen]')) {
        const q = ((QB.last || {}).questions || []).find(q => q.id === x.dataset.qbopen);
        if (q) openModal(questionForm(q), true);
        return;
    }
    if (x = t.closest('[data-qbdel]')) {
        if (confirm('Delete this question?') && await attempt(() => api.del('/api/school/bank/' + x.dataset.qbdel), { success: 'Question deleted' })) {
            closeModal(); drop('qbank'); redrawSchool('qbank');
        }
    }
});

document.addEventListener('change', e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-prepf]')) {
        const [tab, key] = x.dataset.prepf.split(':');
        PREP.f[tab] = { ...(PREP.f[tab] || {}), [key]: t.value };
        redrawSchool('prep');
        return;
    }
    if (t.closest('.prep-run')) { PREP.answers[t.name] = t.value; return; }
    if (x = t.closest('[data-qbf]')) { QB.f[x.dataset.qbf] = t.value; redrawSchool('qbank'); return; }
    const form = t.closest('[data-qbsave]');
    if (form && (t.matches('[data-qbbank]') || t.matches('[data-qbkind]'))) {
        const bank = form.querySelector('[data-qbbank]').value, kind = form.querySelector('[data-qbkind]').value;
        form.querySelectorAll('[data-qbexam]').forEach(n => { n.hidden = bank !== 'exam'; });
        form.querySelectorAll('[data-qbschool]').forEach(n => { n.hidden = bank !== 'school'; });
        form.querySelector('[data-qbmcq]').hidden = kind !== 'mcq';
        form.querySelector('[data-qbtheory]').hidden = kind !== 'theory';
    }
    if (t.matches('[data-qbfile]') && t.files[0]) {
        const r = new FileReader();
        r.onload = () => { t.closest('form').querySelector('[name=csv]').value = r.result; };
        r.readAsText(t.files[0]);
    }
});

document.addEventListener('input', e => {
    if (e.target.closest('.prep-run') && e.target.tagName === 'TEXTAREA') PREP.answers[e.target.name] = e.target.value;
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-mfpay]')) {
        e.preventDefault();
        const r = await attempt(() => api.post('/api/school/pay/start', { invoice_id: f.dataset.mfpay, amount: formValues(f).amount }));
        if (r && r.authorization_url) location.href = r.authorization_url;
        return;
    }
    if (f = e.target.closest('[data-prepsubmit]')) {
        e.preventDefault();
        const a = PREP.attempt, missing = a.questions.filter(q => PREP.answers[q.id] == null || PREP.answers[q.id] === '').length;
        if (missing && !confirm(`${plural(missing, 'question')} not answered. Submit anyway?`)) return;
        const r = await attempt(() => api.post(`/api/school/practice/${a.id}/submit`, { answers: PREP.answers }));
        if (r) {
            PREP.attempt = null; PREP.result = r; drop('practice'); scrollTo(0, 0); redrawSchool('prep');
            if (r.basics.status === 'processing') pollBasics(r.id);
        }
        return;
    }
    if (f = e.target.closest('[data-qbsave]')) {
        e.preventDefault();
        const v = formValues(f), id = f.dataset.qbsave;
        const body = { bank: v.bank, exam: v.exam, subject: v.subject, year: v.year, session: v.session, class_id: v.class_id, course_id: v.course_id,
            kind: v.kind, body: v.body, marks: v.marks, explanation: v.explanation,
            options: v.kind === 'mcq' ? [0, 1, 2, 3, 4].map(k => v['opt' + k]).filter(Boolean) : [], answer: v.kind === 'mcq' ? v.answer_mcq : v.answer_theory };
        if (await attempt(() => id ? api.put('/api/school/bank/' + id, body) : api.post('/api/school/bank', body), { success: 'Question saved' })) {
            closeModal(); drop('qbank'); redrawSchool('qbank');
        }
        return;
    }
    if (f = e.target.closest('[data-qbimport]')) {
        e.preventDefault();
        const r = await attempt(() => api.post('/api/school/bank/import', { csv: formValues(f).csv, defaults: { bank: QB.f.bank } }));
        if (r) {
            closeModal(); drop('qbank'); redrawSchool('qbank');
            toast(r.skipped.length ? `${plural(r.added, 'question')} imported. Row ${r.skipped[0].row} skipped: ${r.skipped[0].problem}` : `${plural(r.added, 'question')} imported`);
        }
    }
});

// The bank tab lives in QB.f, not TAB, so switching tabs keeps the other filters tidy.
document.addEventListener('click', e => {
    const x = e.target.closest('[data-stab^="qbbank:"]');
    if (!x) return;
    QB.f = { bank: x.dataset.stab.split(':')[1] };
});
