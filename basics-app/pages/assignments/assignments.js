// ======================================================================
// assignments.js
// Student Assignments: the quizzes and tests open to you, and your results.
// Also holds the state shared by the quiz, theory test and result screens.
// ======================================================================

let takingTest = null;          // the test being taken (or previewed)
let takeAnswers = {};           // question index -> { choice, text }
let resultSubId = null;         // the submission whose result is showing
let resultSub = null, resultWaiting = false, resultError = '';

const isAllChoice = t => t.questions.length > 0 && t.questions.every(q => q.t === 'Multiple choice');
const qMarks = q => q.marks !== undefined ? q.marks : (q.c || []).reduce((a, c) => a + (+c[1] || 0), 0);

function startTest(id) {
    const t = TEST_DATA[id];
    if (!t)
        return;
    takingTest = t;
    takeAnswers = {};
    if (typeof photoState !== 'undefined') photoState = {};
    resultSubId = null;
    resultSub = null;
    quizIndex = 0;
    selectedOption = -1;
    testConfirmed = false;
    showPage(isAllChoice(t) ? 'quiz' : 'theory');
}

// Send the answers, then wait for the server to mark the work and build the Basics.
async function submitTest() {
    const t = takingTest;
    const answers = t.questions.map((q, i) => ({ q: i, choice: (takeAnswers[i] || {}).choice ?? null, text: (takeAnswers[i] || {}).text || '' }));
    const sub = await attempt(() => api.post(`/api/tests/${t.id}/submit`, { answers }));
    if (!sub)
        return false;
    resultSubId = sub.id;
    resultSub = sub;
    resultError = '';
    resultWaiting = sub.status === 'processing';
    takingTest = null;
    showPage('quiz');
    if (resultWaiting)
        watchSubmission(sub.id);
    refreshData({ draw: false });
    return true;
}

async function watchSubmission(id) {
    for (let i = 0; i < 90 && resultSubId === id; i++) {
        await new Promise(r => setTimeout(r, 2000));
        let sub;
        try {
            sub = await api.get('/api/submissions/' + id);
        }
        catch (e) {
            resultError = e.message;
            break;
        }
        if (sub.status !== 'processing') {
            resultSub = sub;
            resultWaiting = false;
            await refreshData({ draw: false });
            if (currentPage === 'quiz' && resultSubId === id)
                redraw();
            return;
        }
    }
    if (resultSubId === id) {
        resultWaiting = false;
        resultError = resultError || 'This is taking longer than usual. Check Assignments again in a minute.';
        if (currentPage === 'quiz')
            redraw();
    }
}

async function openResult(subId) {
    resultSubId = subId;
    resultSub = null;
    resultError = '';
    resultWaiting = true;
    takingTest = null;
    showPage('quiz');
    try {
        resultSub = await api.get('/api/submissions/' + subId);
        resultWaiting = resultSub.status === 'processing';
        if (resultWaiting)
            watchSubmission(subId);
    }
    catch (e) {
        resultWaiting = false;
        resultError = e.message;
    }
    if (currentPage === 'quiz')
        redraw();
}

const statusLabel = s => ({ processing: 'Processing', failed: 'Problem', Ungraded: 'Submitted', Graded: 'Marked' }[s] || s);

pages.assign = () => {
    const list = Object.values(TEST_DATA);
    return pageHeader('Assignments', 'Quizzes, tests and assignments for your courses.') + `<div class='card'>${list.map(t => {
        const m = t.my_submission, flow = m && FLOWS.find(f => f.kind === 'test' && f.submission_id === m.id);
        const info = `${E(t.course_code)} · ${t.question_count} question${t.question_count === 1 ? '' : 's'} · ${t.marks} marks · Due ${E(fmtDay(t.due_at))}`;
        if (!m)
            return listRow(E(t.title), info, t.status === 'Closed' ? 'Closed' : 'Pending', t.status === 'Closed' ? '' : `<button class='btn p' data-st='${E(t.id)}'>${isAllChoice(t) ? 'Start quiz' : 'Start test'}</button>`);
        const score = m.status === 'Graded' && m.score !== null ? ` · ${m.score}/${m.max_score}` : '';
        return listRow(E(t.title), info + score, statusLabel(m.status), `<span style='display:flex;gap:6px'><button class='btn' data-rs='${E(m.id)}'>View result</button>${flow ? `<button class='btn p' data-open-flow='${E(flow.id)}'>View Basics</button>` : ''}</span>`);
    }).join('') || (COURSES.some(c => !c[6])
        ? `<p class='sub'>No assignments yet. When your ${typeof SCHOOL !== 'undefined' && SCHOOL ? 'teachers set' : 'instructor sets'} a quiz, test or assignment, it shows up here with its due date.</p>`
        : `<p class='sub'>No assignments yet. ${typeof SCHOOL !== 'undefined' && SCHOOL ? `You aren't in any courses yet. Your ${UNI() ? 'courses appear once your registration is approved' : 'school adds you to your class’s courses'}.` : 'Join a course from the Courses page to see its assignments.'}</p>`)}</div>`;
};

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-st]')) {
        startTest(x.dataset.st);
        return;
    }
    if (x = t.closest('[data-rs]'))
        openResult(x.dataset.rs);
});
