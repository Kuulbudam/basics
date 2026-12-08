// ======================================================================
// school-results.js
// Score entry per class and subject, the class broadsheet with checks for
// missing or suspicious scores, and report cards: teacher comments (drafted
// by AI for the teacher to edit), the principal's comment, and publishing to
// parents. reportCardHtml() is also used by the parent pages.
// ======================================================================

pages.sres = () => {
    if (UNI()) return uniResults();
    const dir = load('dir', '/api/school/directory', 'sres');
    const tab = TAB.res || 'scores';
    const head = pageHeader('Results', 'Scores, broadsheets and report cards for the current term.') ;
    if (!dir) return loading('Results');
    if (dir.error) return failed('Results', dir);
    if (!dir.classes.length) return head + `<div class='card'>${empty('No classes yet. Create classes on the Students page first.')}</div>`;
    const k = TAB.resk || dir.classes[0].id;
    const bar = `<div class='sbar'><select class='ssearch' data-resk aria-label='Class'>${dir.classes.map(c => `<option value='${c.id}'${c.id === k ? ' selected' : ''}>${E(c.name)}</option>`).join('')}</select>${tabsBar('res', [['scores', 'Enter scores'], ['sheet', 'Broadsheet'], ['cards', 'Report cards']], tab)}</div>`;
    if (tab === 'sheet') return head + bar + broadsheetView(k);
    if (tab === 'cards') return head + bar + cardsView(k);
    return head + bar + scoresView(k);
};

function scoresView(k) {
    const subs = load('subs:' + k, `/api/school/results/${k}/subjects`, 'sres');
    if (!subs) return loading('', '');
    if (subs.error) return empty(subs.error);
    const sub = TAB.ressub || subs[0] || '';
    const picker = `<div class='row' style='gap:8px;flex-wrap:wrap;margin-bottom:12px'><select class='ssearch' data-ressub aria-label='Subject'>${subs.map(s => `<option${s === sub ? ' selected' : ''}>${E(s)}</option>`).join('')}<option value='__new'>+ Add a subject</option></select></div>`;
    if (!sub) return picker + `<div class='card'>${empty('Add the first subject for this class.')}</div>`;
    const d = load(`sheet:${k}:${sub}`, `/api/school/results/${k}/sheet?subject=${encodeURIComponent(sub)}`, 'sres');
    if (!d) return picker + loading('', '');
    if (d.error) return picker + empty(d.error);
    const edit = can('results', 'edit');
    return picker + `<div class='card'><div class='row' style='justify-content:space-between'><b>${E(d.subject)} · ${E(d.class)}</b><span class='sub'>CA out of ${d.ca_max} · exam out of ${d.exam_max}</span></div>
<form data-ressave='${k}'><input type='hidden' name='subject' value='${E(d.subject)}'><table class='tb sres-t'><thead><tr><th>Student</th><th class='nr'>CA</th><th class='nr'>Exam</th><th class='nr'>Total</th><th>Grade</th></tr></thead><tbody>${d.rows.map(r => `<tr><td><b>${E(r.name)}</b>${r.locked ? ' ' + pill('Published', 'ok') : ''}</td><td class='nr'><input type='number' step='0.5' min='0' max='${d.ca_max}' name='ca-${r.id}' value='${r.ca ?? ''}' ${edit && (!r.locked || can('results', 'approve')) ? '' : 'disabled'} aria-label='CA score for ${E(r.name)}'></td><td class='nr'><input type='number' step='0.5' min='0' max='${d.exam_max}' name='exam-${r.id}' value='${r.exam ?? ''}' ${edit && (!r.locked || can('results', 'approve')) ? '' : 'disabled'} aria-label='Exam score for ${E(r.name)}'></td><td class='nr'><b>${r.total ?? ''}</b></td><td>${r.grade ? pill(r.grade, r.grade === 'F' ? 'bad' : r.grade <= 'B' ? 'ok' : 'n') : ''}</td></tr>`).join('') || `<tr><td colspan='5'>${empty('No students in this class.')}</td></tr>`}</tbody></table>
${edit ? `<div class='sform-foot'><button class='btn p' type='submit'>Save scores</button>${d.spaces && d.spaces.length ? `<button class='btn' type='button' data-cafill='sec'>Fill CA from tests</button>` : ''}<span class='sub'>Leave both boxes empty to remove a score.</span></div>` : ''}</form></div>`;
}

// Pick which marked tests count towards CA; each student's average on them is
// scaled to the CA maximum. Used by the secondary and university score sheets.
function caFillForm(groups, caMax) {
    return `<h2>Fill CA from tests</h2><p class='sub'>Each student's average on the tests you tick becomes their CA, scaled to ${caMax} (an 80% average gives ${Math.round(caMax * 0.8 * 10) / 10}). A test a student didn't submit counts as 0. Exam scores are kept. You can still edit any score afterwards.</p>
<form class='sform' data-cafillgo>${groups.map(g => `${g.title ? `<h3 class='sfh'>${E(g.title)}</h3>` : ''}<div class='kpick'>${g.tests.map(t => `<label class='kp'><input type='checkbox' name='t-${t.id}' data-course='${g.id || ''}' checked><span>${E(t.title)}</span><span class='sub'>${E(t.kind || '')}${t.marked != null ? ' · ' + t.marked + ' marked' : ''}</span></label>`).join('')}</div>`).join('')}
<div class='sform-foot'><button class='btn p' type='submit'>Fill CA</button></div></form>`;
}
let CAFILL = null;

function broadsheetView(k) {
    const b = load('board:' + k, `/api/school/results/${k}/broadsheet`, 'sres');
    if (!b) return loading('', '');
    if (b.error) return empty(b.error);
    if (!b.subjects.length) return `<div class='card'>${empty('No scores entered for this class yet.')}</div>`;
    return `${b.checks.length ? `<div class='card sfpend'><b>Check before publishing</b>${b.checks.slice(0, 12).map(c => `<div class='sub'>• ${E(c)}</div>`).join('')}</div>` : ''}
<div class='card stable'><div class='row' style='justify-content:space-between'><b>${E(b.class)} · ${E(b.term)}</b><span class='sub'>Class average ${b.class_average ?? '—'}</span></div><table class='tb'><thead><tr><th>Student</th>${b.subjects.map(s => `<th class='nr'>${E(s)}</th>`).join('')}<th class='nr'>Total</th><th class='nr'>Average</th>${b.show_positions ? "<th class='nr'>Position</th>" : ''}</tr></thead><tbody>${b.rows.map(r => `<tr><td><b>${E(r.name)}</b></td>${b.subjects.map(s => `<td class='nr'>${r.scores[s] ?? `<span class='sp sp-bad'>—</span>`}</td>`).join('')}<td class='nr'>${r.total}</td><td class='nr'><b>${r.average ?? '—'}</b></td>${b.show_positions ? `<td class='nr'><b>${E(r.position_label || r.position || '')}</b>${r.out_of ? ` <span class='sub'>/ ${r.out_of}</span>` : ''}</td>` : ''}</tr>`).join('')}</tbody></table></div>
<div class='sform-foot noprint'><button class='btn' data-print>Print broadsheet</button></div>`;
}

function cardsView(k) {
    const b = load('board:' + k, `/api/school/results/${k}/broadsheet`, 'sres');
    if (!b) return loading('', '');
    if (b.error) return empty(b.error);
    const drafts = SC['drafts:' + k] || {}, approve = can('results', 'approve');
    const pub = b.rows.filter(r => r.card === 'published').length;
    return `<div class='sbar'><span class='sub'>${pub} of ${b.rows.length} report cards published</span><div class='row' style='gap:8px'>${can('results', 'edit') ? `<button class='btn' data-resdraft='${k}'>Draft comments with AI</button>` : ''}${approve ? `<button class='btn p' data-respub='${k}'>Publish all to parents</button>` : ''}</div></div>
<div class='scards'>${b.rows.map(r => `<div class='card scard'><div class='row' style='justify-content:space-between'><b>${E(r.name)}</b>${pill(r.card === 'published' ? 'Published' : 'Draft', r.card === 'published' ? 'ok' : 'wait')}</div><div class='sub'>Average ${r.average ?? '—'}${r.missing.length ? ` · missing ${r.missing.length} subject${r.missing.length > 1 ? 's' : ''}` : ''}</div>
${drafts[r.id] ? `<label class='fl fw' style='margin-top:10px'>Form teacher's comment ${drafts[r.id].ai ? pill('AI draft: check it', 'wait') : ''}<textarea class='ans' data-rescom='${r.id}'>${E(drafts[r.id].comment)}</textarea></label><div class='sform-foot'><button class='btn sm p' data-ressavecard='${r.id}'>Save comment</button></div>` : ''}
<div class='sform-foot'><button class='btn sm' data-rescard='${r.id}'>Open report card</button></div></div>`).join('')}</div>`;
}

function reportCardHtml(c, editable) {
    const a = c.attendance || {};
    return `<div class='srep'><div class='srep-h'><div><b class='srep-s'>${E(c.school)}</b><div class='sub'>Report card · ${E(c.term)}</div></div>${pill(c.status === 'published' ? 'Published' : 'Draft', c.status === 'published' ? 'ok' : 'wait')}</div>
<div class='srep-who'><div><span class='sub'>Student</span><b>${E(c.student)}</b></div><div><span class='sub'>Class</span><b>${E(c.class_name)}</b></div><div><span class='sub'>Admission no.</span><b>${E(c.matric)}</b></div><div><span class='sub'>Average</span><b>${c.average ?? '—'}</b></div>${c.total != null ? `<div><span class='sub'>Total score</span><b>${c.total}</b></div>` : ''}${c.position ? `<div><span class='sub'>Position in ${W('class')}</span><b>${E(c.position_label || c.position)}${c.out_of ? ` <span class='sub'>of ${c.out_of}</span>` : ''}</b></div>` : ''}<div><span class='sub'>Attendance</span><b>${a.rate == null ? '—' : a.rate + '%'}</b></div></div>
<table class='tb'><thead><tr><th>Subject</th><th class='nr'>CA</th><th class='nr'>Exam</th><th class='nr'>Total</th><th>Grade</th><th>Remark</th></tr></thead><tbody>${c.subjects.map(s => `<tr><td>${E(s.subject)}</td><td class='nr'>${s.ca ?? ''}</td><td class='nr'>${s.exam ?? ''}</td><td class='nr'><b>${s.total ?? ''}</b></td><td>${E(s.grade)}</td><td class='sub'>${E(s.remark)}</td></tr>`).join('')}</tbody></table>
${editable ? `<form class='sform' data-rescardsave='${c.student_id}'><label class='fl fw'>Form teacher's comment<textarea class='ans' name='teacher_comment'>${E(c.teacher_comment)}</textarea></label>${can('results', 'approve') ? `<label class='fl fw'>Principal's comment<textarea class='ans' name='principal_comment'>${E(c.principal_comment)}</textarea></label>` : c.principal_comment ? `<p><b>Principal:</b> ${E(c.principal_comment)}</p>` : ''}<div class='sform-foot noprint'><button class='btn p' type='submit'>Save comments</button>${can('results', 'approve') ? `<button class='btn' type='button' data-rescardpub='${c.student_id}:${c.status === 'published' ? 'draft' : 'published'}'>${c.status === 'published' ? 'Unpublish' : 'Publish to parent'}</button>` : ''}<button class='btn' type='button' data-print>Print</button></div></form>`
            : `${c.teacher_comment ? `<p class='srep-c'><b>Form teacher:</b> ${E(c.teacher_comment)}</p>` : ''}${c.principal_comment ? `<p class='srep-c'><b>Principal:</b> ${E(c.principal_comment)}</p>` : ''}<div class='sform-foot noprint'><button class='btn' data-print>Print or save as PDF</button></div>`}</div>`;
}

const resChanged = k => { drop('board:' + k, 'overview'); redrawSchool('sres'); };

document.addEventListener('change', e => {
    if (e.target.matches('[data-resk]')) { TAB.resk = e.target.value; TAB.ressub = ''; redrawSchool('sres'); }
    if (e.target.matches('[data-ressub]')) {
        let v = e.target.value;
        if (v === '__new') {
            v = (prompt('Subject name (for example Mathematics)') || '').trim();
            if (!v) return redrawSchool('sres');
            const k = TAB.resk || SC.dir.classes[0].id;
            SC['subs:' + k] = [...new Set([...(SC['subs:' + k] || []), v])].sort();
        }
        TAB.ressub = v;
        redrawSchool('sres');
    }
});

document.addEventListener('submit', async e => {
    let f;
    if (f = e.target.closest('[data-ressave]')) {
        e.preventDefault();
        const k = f.dataset.ressave, v = formValues(f), sheet = SC[`sheet:${k}:${v.subject}`];
        const rows = sheet.rows.filter(r => !r.locked || can('results', 'approve')).map(r => ({ id: r.id, ca: v['ca-' + r.id], exam: v['exam-' + r.id] }));
        const out = await attempt(() => api.post(`/api/school/results/${k}/sheet`, { subject: v.subject, rows }), { success: 'Scores saved' });
        if (out) { SC[`sheet:${k}:${v.subject}`] = out; drop('subs:' + k); resChanged(k); }
    } else if (f = e.target.closest('[data-rescardsave]')) {
        e.preventDefault();
        const c = await attempt(() => api.put('/api/school/report-cards/' + f.dataset.rescardsave, formValues(f)), { success: 'Saved' });
        if (c) { openModal(reportCardHtml(c, true), true); resChanged(TAB.resk || SC.dir.classes[0].id); }
    }
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-cafill]')) {
        if (x.dataset.cafill === 'sec') {
            const k = TAB.resk || SC.dir.classes[0].id, subs = SC['subs:' + k] || [], sub = TAB.ressub || subs[0];
            const d = SC[`sheet:${k}:${sub}`];
            CAFILL = { url: `/api/school/results/${k}/ca-from-tests`, body: { subject: sub, term_id: d.term_id }, key: `sheet:${k}:${sub}` };
            openModal(caFillForm(d.spaces.map(sp => ({ id: sp.id, title: d.spaces.length > 1 ? `${sp.code || ''} ${sp.title || ''}`.trim() : '', tests: sp.tests })), d.ca_max), true);
        } else {
            const id = x.dataset.cafill, d = SC['usheet:' + id];
            CAFILL = { url: `/api/school/uni/courses/${id}/ca-from-tests`, body: {}, key: 'usheet:' + id };
            openModal(caFillForm([{ id: d.space_id, title: '', tests: d.space_tests }], d.ca_max), true);
        }
        return;
    }
    if (x = t.closest('[data-rescard]')) {
        const c = await attempt(() => api.get('/api/school/report-cards/' + x.dataset.rescard));
        if (c) openModal(reportCardHtml(c, can('results', 'edit')), true);
        return;
    }
    if (x = t.closest('[data-rescardpub]')) {
        const [id, status] = x.dataset.rescardpub.split(':');
        const c = await attempt(() => api.put('/api/school/report-cards/' + id, { status }), { success: status === 'published' ? 'Published. The parent has been told.' : 'Unpublished' });
        if (c) { openModal(reportCardHtml(c, true), true); resChanged(TAB.resk || SC.dir.classes[0].id); }
        return;
    }
    if (x = t.closest('[data-resdraft]')) {
        x.disabled = true; x.textContent = 'Drafting…';
        const d = await attempt(() => api.post(`/api/school/results/${x.dataset.resdraft}/comments/draft`, {}));
        if (d) { SC['drafts:' + x.dataset.resdraft] = Object.fromEntries(d.map(r => [r.id, r])); toast(d.length ? 'Drafts ready. Read and edit each one before saving.' : 'Enter scores first.'); }
        redrawSchool('sres');
        return;
    }
    if (x = t.closest('[data-ressavecard]')) {
        const id = x.dataset.ressavecard, text = $(`[data-rescom='${id}']`).value;
        if (await attempt(() => api.put('/api/school/report-cards/' + id, { teacher_comment: text }), { success: 'Comment saved' })) {
            const k = TAB.resk || SC.dir.classes[0].id;
            delete (SC['drafts:' + k] || {})[id];
            resChanged(k);
        }
        return;
    }
    if (x = t.closest('[data-respub]')) {
        if (!confirm('Publish every report card in this class? Parents and students are told and can read them.')) return;
        const r = await attempt(() => api.post(`/api/school/results/${x.dataset.respub}/publish`, {}));
        if (r) { toast(`${r.published} report cards published`); resChanged(x.dataset.respub); }
    }
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-cafillgo]');
    if (!f || !CAFILL) return;
    e.preventDefault();
    const ticked = [...f.querySelectorAll('input[type=checkbox]:checked')];
    if (!ticked.length) return toast('Tick at least one test.');
    const body = { ...CAFILL.body, test_ids: ticked.map(b => b.name.slice(2)) };
    if (ticked[0].dataset.course) body.course_id = ticked[0].dataset.course;
    if (new Set(ticked.map(b => b.dataset.course)).size > 1) return toast('Choose tests from one course at a time.');
    if (await attempt(() => api.post(CAFILL.url, body), { success: 'CA filled from tests. Check the scores, then save or submit.' })) {
        closeModal(); drop(CAFILL.key, 'uboard'); redrawSchool('sres');
    }
});
