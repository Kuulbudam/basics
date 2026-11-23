// ======================================================================
// theory-test.js
// Written (and mixed) tests: the student answers every question on one
// page. Instructors also preview a test here from the builder.
// ======================================================================

let testConfirmed = false;

pages.theory = () => {
    const t = takingTest;
    if (!t)
        return pageHeader('Test', 'Choose a test from your assignments.') + `<button class='btn p' data-v='assign'>Go to assignments</button>`;
    const preview = !!t.preview, total = t.questions.reduce((a, q) => a + qMarks(q), 0);
    return (preview ? `<div class='alert' style='margin:0 0 14px'><span><b>Preview</b><br><span class='sub'>This is how students will see the test.</span></span><button class='btn' data-v='tcreate'>Back to builder</button></div>` : '') + pageHeader(E(t.title || 'Untitled test'), `${t.questions.length} questions · ${total} marks`) + `<div class='two'><div class='stack'>${t.questions.map((q, i) => `<div class='card'><div class='row' style='justify-content:space-between'><b>Question ${i + 1}</b><span class='sub'>${qMarks(q)} marks</span></div><p>${E(q.q) || '(No question text yet)'}</p>${q.t === 'Multiple choice' ? `<div class='acc' style='grid-template-columns:1fr 1fr'>${(q.options || []).map((o, j) => `<button class='ac${(takeAnswers[i] || {}).choice === j ? ' s' : ''}' data-tc='${i}:${j}'><b style='font-size:14px'>${'ABCDEFGH'[j]}. ${E(o)}</b></button>`).join('')}</div>` : `<textarea class='ans' data-tt='${i}' style='min-height:120px' aria-label='Answer to question ${i + 1}' placeholder='Show your working, one step per line'>${E((takeAnswers[i] || {}).text || '')}</textarea>`}</div>`).join('')}<div class='card'><label class='sub'><input type='checkbox' id='tconf' ${testConfirmed ? 'checked' : ''}> I confirm this is my own work.</label><div style='margin-top:12px'>${preview ? `<span class='sub'>Submitting is switched off in preview.</span>` : `<button class='cta' data-ts>Submit test</button>`}</div></div></div><div class='stack'><div class='card'><b>Questions</b>${t.questions.map((q, i) => `<div class='li'><span>Question ${i + 1}</span><span class='sub'>${qMarks(q)} marks</span></div>`).join('')}</div><div class='card hero'><b>Before you submit</b><p class='sub'>Write one step of your working per line. A Basics is built for every concept you miss.</p></div></div></div>`;
};

document.addEventListener('input', e => {
    const t = e.target;
    if (t.dataset.tt !== undefined) {
        const i = +t.dataset.tt;
        takeAnswers[i] = { ...(takeAnswers[i] || {}), text: t.value };
    }
});

document.addEventListener('change', e => {
    if (e.target.id === 'tconf')
        testConfirmed = e.target.checked;
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'theory' || !takingTest)
        return;
    if (x = t.closest('[data-tc]')) {
        const [i, j] = x.dataset.tc.split(':').map(Number), keep = window.scrollY;
        takeAnswers[i] = { ...(takeAnswers[i] || {}), choice: j };
        $('#v-theory').innerHTML = pages.theory();
        window.scrollTo(0, keep);
        return;
    }
    if (t.closest('[data-ts]')) {
        if (!$('#tconf').checked) {
            toast('Please confirm this is your own work');
            return;
        }
        const filled = takingTest.questions.some((q, i) => ((takeAnswers[i] || {}).text || '').trim() || (takeAnswers[i] || {}).choice !== undefined);
        if (!filled) {
            toast('Answer at least one question first');
            return;
        }
        const btn = t.closest('[data-ts]');
        btn.disabled = true;
        if (!await submitTest())
            btn.disabled = false;
    }
});
