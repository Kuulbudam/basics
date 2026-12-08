// ======================================================================
// submissions.js
// Instructor submissions list and the single-submission marking screen.
// ======================================================================

let currentSubmissionId = null, subLoading = false, subError = '';
const SUB_DETAIL = {};          // submission id -> full record from the server
let gradeState = {};            // { crit: { 'q:c': 1|0 }, feedback }

const statusText = s => ({ processing: 'Processing', failed: 'Problem' }[s] || s);

const filteredSubmissions = () => {
    let r = SUBMISSIONS.filter(x => (submissionFilters.c === 'All' || x[1] === submissionFilters.c) && (submissionFilters.a === 'All' || x[2] === submissionFilters.a) && (submissionFilters.s === 'All' || x[4] === submissionFilters.s) && (submissionFilters.d === 'Any' || (submissionFilters.d === 'Today' ? x[7] <= 0 : submissionFilters.d === 'Last 3 days' ? x[7] <= 3 : x[7] > 3)) && x[0].toLowerCase().includes(submissionFilters.q.toLowerCase()));
    if (submissionFilters.o === 'Oldest first')
        r = [...r].reverse();
    if (submissionFilters.o === 'Ungraded first')
        r = [...r].sort((a, b) => (a[4] === 'Graded') - (b[4] === 'Graded'));
    return r;
};

const submissionRows = () => {
    const r = filteredSubmissions();
    return `<p class='sub'>Showing ${r.length} of ${SUBMISSIONS.length} submissions</p>` + (r.length ? table(['Student', 'Assignment', 'Submitted', 'Status', 'Score', ''], r.map(x => [E(x[0]) + (SUBMISSION_DATA[x[8]] && SUBMISSION_DATA[x[8]].source === 'instructor_upload' ? ` <span class='b'>Uploaded by you</span>` : ''), E(x[2]), E(x[3]), `<span class='b${x[4] === 'Graded' ? ' ok' : ''}'>${E(statusText(x[4]))}</span>`, x[6] ? E(x[6]) : '–', `<button class='btn p' data-rv='${E(x[8])}'>${x[4] === 'Graded' ? 'View' : x[4] === 'Ungraded' ? 'Grade' : 'Open'}</button>`])) : `<p class='sub'>No submissions match these filters.</p>`);
};

pages.sublist = () => pageHeader('Submissions', 'Recent work from your students. Filter by course, assignment or status.', `<button class='btn' data-v='upl'>Upload scripts</button> <button class='btn' data-fc>Clear filters</button>`) + `<div class='card'><div class='row'>${filterSearch('s', 'q', 'Student name')}${filterSelect('Course', 's', 'c', COURSE_FILTER_OPTIONS())}${filterSelect('Assignment', 's', 'a', ['All', ...new Set(SUBMISSIONS.map(x => x[2]))])}${filterSelect('Status', 's', 's', ['All', 'Ungraded', 'Graded', 'processing', 'failed'])}${filterSelect('Submitted', 's', 'd', ['Any', 'Today', 'Last 3 days', 'Older'])}${filterSelect('Sort', 's', 'o', ['Newest', 'Oldest first', 'Ungraded first'])}</div><div id='sl'>${submissionRows()}</div></div>`;

// ---------------------------------------------------------------- the marking screen
function loadSubmission(id) {
    if (subLoading || SUB_DETAIL[id])
        return;
    subLoading = true;
    subError = '';
    api.get('/api/submissions/' + id).then(d => {
        SUB_DETAIL[id] = d;
        subLoading = false;
        resetGrading(d);
        if (currentPage === 'subm')
            $('#v-subm').innerHTML = pages.subm();
    }).catch(e => {
        subLoading = false;
        subError = e.message;
        if (currentPage === 'subm')
            $('#v-subm').innerHTML = pages.subm();
    });
}

// Start a fresh set of marks. Multiple-choice questions the student got right start as "Full";
// written answers start from the marks Basics suggested against the marking guide.
function resetGrading(d) {
    const crit = {}, rep = ((d.diagnosis || {}).questions) || [];
    d.questions.forEach((q, i) => {
        const r = rep.find(x => x.number === i + 1);
        (q.c || []).forEach((c, j) => {
            const ai = r && r.marks && r.marks[j];
            crit[i + ':' + j] = q.t === 'Multiple choice' ? (r && r.correct ? 1 : 0) : (ai && ai.met ? 1 : 0);
        });
    });
    gradeState = { crit, feedback: d.feedback || '' };
}

const gradeTotals = d => {
    let earned = 0, total = 0;
    d.questions.forEach((q, i) => (q.c || []).forEach((c, j) => {
        total += +c[1] || 0;
        earned += (+c[1] || 0) * (gradeState.crit[i + ':' + j] || 0);
    }));
    return { earned, total, fraction: total ? earned / total : 0 };
};

const reportFor = (d, i) => (((d.diagnosis || {}).questions) || []).find(x => x.number === i + 1);
const suggested = d => (((d.diagnosis || {}).questions) || []).some(x => x.marks && x.marks.length);
const aiNote = (d, i, j) => {
    const r = reportFor(d, i), m = r && r.marks && r.marks[j];
    return m && m.comment ? `<span class='sub' style='display:block;font-size:12px'>Basics: ${E(m.comment)}</span>` : '';
};

function studentResponse(d) {
    const rep = ((d.diagnosis || {}).questions) || [];
    if (!rep.length)
        return `<p class='sub'>${d.status === 'processing' ? 'Still being processed…' : 'No response recorded.'}</p>`;
    return rep.map(q => {
        if (q.skipped)
            return `<p><b>Question ${q.number}</b> <span class='b'>Skipped</span></p>`;
        if (q.kind === 'choice')
            return `<p><b>Question ${q.number}.</b> ${E(q.question)}</p><div class='step${q.correct ? '' : ' bad'}'><span>Chose: ${E(q.chosen)}</span><span class='b${q.correct ? ' ok' : ''}'>${q.correct ? 'Correct' : 'Incorrect'}</span></div>${q.correct ? '' : `<p class='sub'>Correct answer: ${E(q.right)}</p>`}`;
        return `<p><b>Question ${q.number}.</b> ${E(q.question)}</p>${(q.steps || []).map(st => `<div class='step${st.valid ? '' : ' bad'}'><span>Step ${st.number}: ${E(st.work)}</span>${st.valid ? '' : `<span class='b'>${q.first_invalid_step === st.number ? 'First invalid step' : 'Invalid'}</span>`}</div>`).join('')}${q.final_answer ? `<div class='step'><span>Final answer: ${E(q.final_answer)}</span></div>` : ''}`;
    }).join('');
}

function diagnosisCard(d) {
    const rep = ((d.diagnosis || {}).questions) || [], items = rep.flatMap(q => (q.failures || []).map(f => `<p><b>Question ${q.number}:</b> ${E(f.reason || 'Needs work')} <span class='sub'>Concept: ${E(f.name)}</span></p>`));
    return `<div class='card'><b>Basics diagnosis</b>${items.join('') || `<p class='sub'>No problems found.</p>`}</div>`;
}

pages.subm = () => {
    const id = currentSubmissionId, l = filteredSubmissions(), p = Math.max(l.findIndex(x => x[8] === id), 0), row = SUBMISSIONS.find(x => x[8] === id);
    const nav = `<button class='btn' data-v='sublist'>‹ All submissions</button> <button class='btn' data-sn='-1'>‹ Previous</button> <button class='btn p' data-sn='1'>Next ›</button>`;
    if (!id || !row)
        return pageHeader('Submission review', 'Choose a submission from the list.', `<button class='btn' data-v='sublist'>‹ All submissions</button>`);
    const d = SUB_DETAIL[id];
    if (!d) {
        loadSubmission(id);
        return pageHeader('Submission review', `${E(row[0])} · ${E(row[2])}`, nav) + `<div class='card'>${subError ? E(subError) : 'Loading…'}</div>`;
    }
    const t = gradeTotals(d), canGrade = d.status === 'Ungraded' || d.status === 'Graded';
    return pageHeader('Submission review', `${E(d.student_name)} · ${E(d.test_title)} · ${p + 1} of ${l.length}`, nav) + `<div class='two'><div class='stack'><div class='card'><b>Student response</b><p class='sub'>${d.source === 'instructor_upload' ? 'Handwritten script, transcribed by Basics. Check it against the paper.' : 'Typed by the student.'}</p>${studentResponse(d)}${d.transcription ? `<details style='margin-top:10px'><summary class='sub'>Show the transcription</summary><pre style='white-space:pre-wrap;font-size:12px'>${E(d.transcription)}</pre></details>` : ''}</div>${diagnosisCard(d)}<div class='card'><b>Integrity</b><p class='sub'>Handwriting-similarity and AI-writing checks are not part of this version. Review the work yourself.</p></div></div><div class='stack'><div class='card'><b>Marking guide</b>${d.status === 'Ungraded' && suggested(d) ? `<p class='sub'>Basics suggested these marks. Check each point, change any you disagree with, then submit.</p>` : ''}${d.status === 'failed' ? `<p class='sub'>${E(d.error || 'Processing failed.')}</p><button class='btn p' data-retry='${E(d.id)}'>Retry processing</button>` : d.status === 'processing' ? `<p class='sub'>Still processing. This page will not change until it finishes; reopen it in a moment.</p>` : d.questions.map((q, i) => `<p style='margin:10px 0 2px'><b>Question ${i + 1}</b> <span class='sub'>${E(q.t)}</span></p>${(q.c || []).map((c, j) => `<div class='li'><span>${E(c[0])} <span class='sub'>${E(c[1])}</span>${aiNote(d, i, j)}</span><span style='white-space:nowrap;flex:none'><button class='btn${gradeState.crit[i + ':' + j] ? ' p' : ''}' data-g='${i}:${j}:1'>Full</button> <button class='btn${gradeState.crit[i + ':' + j] ? '' : ' p'}' data-g='${i}:${j}:0'>None</button></span></div>`).join('')}`).join('')}${canGrade ? `<div class='li'><b>Calculated grade</b><span class='big'>${+t.earned.toFixed(1)} / ${t.total}</span></div><label class='fl'>Feedback<textarea class='ans' id='gfb' placeholder='Write feedback for the student'>${E(gradeState.feedback)}</textarea></label><button class='btn p' style='width:100%' data-sg>${d.status === 'Graded' ? 'Update grade' : 'Submit final grade'}</button>${d.status === 'Graded' ? `<p class='sub'>Graded: ${E(d.score_label)}</p>` : ''}` : ''}</div></div></div>`;
};

function clearSubmissionFilters() {
    Object.assign(submissionFilters, {
        q: '', c: 'All', a: 'All', s: 'All', i: 'All', d: 'Any', o: 'Newest'
    });
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-fc]')) {
        clearSubmissionFilters();
        showPage('sublist');
        return;
    }
    if (x = t.closest('[data-rv]')) {
        currentSubmissionId = x.dataset.rv;
        showPage('subm');
        return;
    }
    if (currentPage !== 'subm')
        return;
    if (x = t.closest('[data-sn]')) {
        const l = filteredSubmissions(), p = l.findIndex(r => r[8] === currentSubmissionId), n = Math.min(Math.max(p + +x.dataset.sn, 0), l.length - 1);
        currentSubmissionId = l[n][8];
        $('#v-subm').innerHTML = pages.subm();
        const d = SUB_DETAIL[currentSubmissionId];
        if (d)
            resetGrading(d);
        window.scrollTo(0, 0);
        return;
    }
    if (x = t.closest('[data-g]')) {
        const [i, j, v] = x.dataset.g.split(':');
        const box = $('#gfb');
        if (box)
            gradeState.feedback = box.value;
        gradeState.crit[i + ':' + j] = +v;
        $('#v-subm').innerHTML = pages.subm();
        return;
    }
    if (x = t.closest('[data-retry]')) {
        const r = await attempt(() => api.post(`/api/submissions/${x.dataset.retry}/retry`), { success: 'Processing again…' });
        if (r) {
            delete SUB_DETAIL[currentSubmissionId];
            await refreshData();
        }
        return;
    }
    if (t.closest('[data-sg]')) {
        const d = SUB_DETAIL[currentSubmissionId], feedback = $('#gfb').value, tot = gradeTotals(d);
        const r = await attempt(() => api.post(`/api/submissions/${d.id}/grade`, { fraction: tot.fraction, feedback }), { success: 'Grade submitted' });
        if (r) {
            SUB_DETAIL[d.id] = r;
            resetGrading(r);
            await refreshData({ draw: false });
            $('#v-subm').innerHTML = pages.subm();
        }
    }
});
