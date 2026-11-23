// ======================================================================
// quiz.js
// Multiple-choice quiz (one question at a time) and the result screen that
// both quizzes and theory tests end on.
// ======================================================================

let quizIndex = 0, selectedOption = -1;

// ---------------------------------------------------------------- result screen
function resultScreen() {
    const back = `<button class='btn' data-v='assign'>‹ Back to assignments</button>`;
    if (resultError && !resultSub)
        return `${back}<div class='card' style='margin-top:12px'>${E(resultError)}</div>`;
    if (resultWaiting || !resultSub)
        return pageHeader('Marking your work', 'Basics is reading your answers and building your Basics.') + `<div class='card'><p style='margin:0'><b>Please wait…</b></p><p class='sub'>This page updates by itself. You can also leave and come back; your Basics will be in your notifications when it is ready.</p>${resultError ? `<p class='sub'>${E(resultError)}</p>` : ''}</div>`;
    const s = resultSub, rep = ((s.diagnosis || {}).questions) || [];
    if (s.status === 'failed')
        return pageHeader('Something went wrong', s.test_title) + `<div class='card'><p>We could not finish processing this submission.</p><p class='sub'>${E(s.error || 'Please tell your instructor.')}</p>${back}</div>`;
    const missed = [...new Set(rep.flatMap(q => (q.failures || []).map(f => f.name)))];
    const flow = FLOWS.find(f => f.kind === 'test' && f.submission_id === s.id);
    const graded = s.status === 'Graded' && s.score !== null, pct = graded && s.max_score ? Math.round(s.score / s.max_score * 100) : null;
    const card = q => {
        if (q.skipped)
            return `<div class='card'><span class='b'>Skipped</span><p><b>Question ${q.number}.</b> ${E(q.question)}</p></div>`;
        if (q.kind === 'choice')
            return `<div class='card'><span class='b${q.correct ? ' ok' : ''}'>${q.correct ? 'Correct' : 'Incorrect'}</span><p><b>Question ${q.number}.</b> ${E(q.question)}</p><p class='sub'>Your answer: ${E(q.chosen)}</p>${q.correct ? '' : `<p class='sub'>Correct answer: ${E(q.right)}</p>`}</div>`;
        return `<div class='card'><span class='b${q.correct ? ' ok' : ''}'>${q.correct ? 'Looks right' : 'Needs work'}</span><p><b>Question ${q.number}.</b> ${E(q.question)}</p>${(q.steps || []).map(st => `<div class='step${st.valid ? '' : ' bad'}'><span>Step ${st.number}: ${E(st.work)}</span>${st.valid ? '' : `<span class='b'>${q.first_invalid_step === st.number ? 'First wrong step' : 'Wrong'}</span>`}</div>${st.valid ? '' : `<p class='sub'>${E(st.error || '')}</p>`}`).join('')}${(q.failures || []).length ? `<p class='sub'>Concepts to work on: ${q.failures.map(f => E(f.name)).join(', ')}</p>` : ''}</div>`;
    };
    return pageHeader('Result', E(s.test_title)) + `<div class='two'><div class='stack'>${rep.map(card).join('') || `<div class='card'>Your answers were received.</div>`}</div><div class='stack'><div class='card ct'>${graded ? `<div class='big' style='font-size:44px'>${pct}%</div><p><b>${pct >= 50 ? 'Passed' : 'Needs more work'}</b></p><p class='sub'>${s.score} of ${s.max_score} marks</p>` : `<p><b>Submitted</b></p><p class='sub'>Your instructor will mark your written answers.</p>`}</div><div class='card'><b>Concepts missed</b><p class='sub'>${missed.length ? missed.map(E).join(', ') : 'None'}</p>${flow ? `<button class='btn p' style='width:100%' data-open-flow='${E(flow.id)}'>Continue to Basics</button>` : `<button class='btn p' style='width:100%' data-v='basics'>Go to Basics</button>`}<p class='note2'>Every submission gets a Basics, including correct ones.</p></div></div></div>`;
}

pages.quiz = () => {
    if (resultSubId)
        return resultScreen();
    const t = takingTest;
    if (!t)
        return pageHeader('Quiz', 'Choose a quiz from your assignments.') + `<button class='btn p' data-v='assign'>Go to assignments</button>`;
    const Q = t.questions, q = Q[quizIndex];
    return pageHeader(E(t.title), `Question ${quizIndex + 1} of ${Q.length}`) + `<div class='mb' style='margin-bottom:16px'><i style='width:${quizIndex / Q.length * 100}%'></i></div><div class='two'><div class='stack'><div class='card'><p style='font-size:18px;margin:0 0 12px'>${E(q.q)}</p><div class='acc' style='grid-template-columns:1fr 1fr'>${q.options.map((o, i) => `<button class='ac${selectedOption === i ? ' s' : ''}' data-opt='${i}'><b style='font-size:14px'>${'ABCDEFGH'[i]}. ${E(o)}</b></button>`).join('')}</div><div class='row' style='justify-content:space-between;margin-top:14px'><button class='btn' data-qa='skip'>Skip for now</button><button class='cta' data-qa ${selectedOption < 0 ? 'disabled' : ''}>${quizIndex === Q.length - 1 ? 'Submit quiz' : 'Submit answer'}</button></div></div></div><div class='stack'><div class='card'><b>Quiz stats</b><div class='li'><span>Answered</span><b>${Object.values(takeAnswers).filter(a => a.choice !== null && a.choice !== undefined).length}</b></div></div><div class='card hero'><b>Quick tip</b><p class='sub'>Read every option before you answer.</p></div></div></div>`;
};

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'quiz' || resultSubId || !takingTest)
        return;
    const r = () => { $('#v-quiz').innerHTML = pages.quiz(); };
    if (x = t.closest('[data-opt]')) {
        selectedOption = +x.dataset.opt;
        r();
        $('[data-opt="' + selectedOption + '"]').focus();
        return;
    }
    if (x = t.closest('[data-qa]')) {
        if (x.dataset.qa !== 'skip' && selectedOption < 0)
            return;
        takeAnswers[quizIndex] = { choice: x.dataset.qa === 'skip' ? null : selectedOption, text: '' };
        selectedOption = -1;
        if (quizIndex < takingTest.questions.length - 1) {
            quizIndex++;
            r();
            window.scrollTo(0, 0);
            return;
        }
        x.disabled = true;
        if (!await submitTest())
            x.disabled = false;
    }
});
