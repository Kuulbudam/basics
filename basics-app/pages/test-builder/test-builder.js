// ======================================================================
// test-builder.js
// Instructor test builder: questions, marking criteria, multiple-choice
// options, and saving or publishing the test.
// ======================================================================

const QUESTION_TYPES = ['Theory', 'Calculation', 'Multiple choice'];
const newQuestion = () => ({ t: 'Theory', q: '', c: [['Key idea', '2'], ['Explanation', '1']], r: false, options: [], answer: 0, concept: '' });

let builder = { id: null, title: '', course_id: '', kind: 'Assignment', due: '', late: true, status: 'Draft' };
let TEST_QUESTIONS = [newQuestion()];

const questionMarks = i => TEST_QUESTIONS[i].c.reduce((a, c) => a + (+c[1] || 0), 0), totalMarks = () => TEST_QUESTIONS.reduce((a, _, i) => a + questionMarks(i), 0);

function newBuilder(courseId) {
    builder = { id: null, title: '', course_id: courseId || (SCHOOL_COURSES[0] || {}).id || '', kind: 'Assignment', due: '', late: true, status: 'Draft' };
    TEST_QUESTIONS = [newQuestion()];
}

function openBuilder(testId) {
    const t = TEST_DATA[testId];
    if (!t)
        return;
    builder = { id: t.id, title: t.title, course_id: t.course_id, kind: t.kind, due: t.due_at ? t.due_at.slice(0, 10) : '', late: !!(t.settings && t.settings.late_penalty), status: t.status };
    TEST_QUESTIONS = t.questions.map(q => ({ t: q.t, q: q.q, c: (q.c || []).map(c => [c[0], c[1]]), r: !!q.r, options: [...(q.options || [])], answer: q.answer || 0, concept: q.concept || '' }));
    showPage('tcreate');
}

const KINDS = ['Assignment', 'Test', 'Quiz'];
const LETTERS = 'ABCDEFGH';
const kindWord = () => (builder.kind || 'Assignment').toLowerCase();

// One question: its type, text, and either the options (multiple choice, the
// correct one picked with its radio button) or the marking criteria.
const questionCard = (q, i) => `<section class='card tb-q'><div class='tb-qh'><b>Question ${i + 1}</b><span class='tb-qa'><select data-qt='${i}' aria-label='Question ${i + 1} type'>${QUESTION_TYPES.map(t => `<option${t === q.t ? ' selected' : ''}>${t}</option>`).join('')}</select>${TEST_QUESTIONS.length > 1 ? `<button class='btn sm tb-x' data-rq='${i}' aria-label='Remove question ${i + 1}' title='Remove question'>${icon('trash', 15)}</button>` : ''}</span></div>
<textarea class='ans' data-qx='${i}' aria-label='Question ${i + 1}' placeholder='${q.t === 'Multiple choice' ? 'e.g. What is the SI unit of force?' : q.t === 'Calculation' ? 'e.g. A car accelerates from 0 to 20 m/s in 5 s. Find its acceleration.' : 'e.g. Explain the difference between distance and displacement.'}'>${E(q.q)}</textarea>
${q.t === 'Multiple choice' ? `<div class='tb-sub'><b>Options</b><span class='sub'>Type each option and tick the correct answer.</span></div>
<div class='tb-opts' role='radiogroup' aria-label='Correct answer for question ${i + 1}'>${q.options.map((o, j) => `<div class='tb-opt${q.answer === j ? ' on' : ''}'><label class='tb-rad' title='Mark ${LETTERS[j]} as the correct answer'><input type='radio' name='ans-${i}' data-qans='${i}:${j}' ${q.answer === j ? 'checked' : ''} aria-label='${LETTERS[j]} is correct'><span>${LETTERS[j]}</span></label><input data-qopt='${i}:${j}' value='${E(o)}' placeholder='Option ${LETTERS[j]}' maxlength='300' aria-label='Option ${LETTERS[j]}'>${q.answer === j ? `<span class='tb-ok'>${icon('check', 14)} Correct</span>` : ''}${q.options.length > 2 ? `<button class='tb-del' data-qor='${i}:${j}' aria-label='Remove option ${LETTERS[j]}'>${icon('x', 15)}</button>` : ''}</div>`).join('')}</div>
${q.options.length < 6 ? `<button class='btn sm' data-qoa='${i}'>${icon('plus', 14)} Add option</button>` : ''}
<div class='tb-row'><label class='fl'><span class='fl-l'>Concept it tests <span class='opt'>optional</span></span><input data-qc='${i}' value='${E(q.concept)}' placeholder='e.g. SI units' maxlength='80'></label><label class='fl tb-mk'><span class='fl-l'>Marks</span><input type='number' min='0' step='any' data-qm='${i}' value='${E((q.c[0] || ['', '1'])[1])}'></label></div>
<p class='sub tb-hint'>If a student picks a wrong option, they get Basics on this concept.</p>`
        : `<div class='tb-sub'><b>Marking criteria</b><span class='sub'>What a full answer must show, and the marks for each part.</span></div>
<div class='tb-crit'>${q.c.map((c, j) => `<div class='tb-c'><input data-cn='${i}:${j}' value='${E(c[0])}' aria-label='Criterion ${j + 1}' placeholder='e.g. Correct formula'><span class='tb-cm'><input type='number' min='0' step='any' data-cm='${i}:${j}' value='${E(c[1])}' aria-label='Marks for criterion ${j + 1}'><span class='sub'>marks</span></span>${q.c.length > 1 ? `<button class='tb-del' data-cr='${i}:${j}' aria-label='Remove criterion ${j + 1}'>${icon('x', 15)}</button>` : ''}</div>`).join('')}</div>
<div class='tb-foot'><button class='btn sm' data-ac='${i}'>${icon('plus', 14)} Add criterion</button><span class='sub'>Question total: <b id='sq${i}'>${questionMarks(i)}</b> marks</span></div>
${q.t === 'Calculation' ? `<label class='tb-sw'><input type='checkbox' data-ru='${i}' ${q.r ? 'checked' : ''}><span>Bonus mark if only the final step is wrong</span></label>` : ''}`}</section>`;

pages.tcreate = () => pageHeader(builder.id ? `Edit ${kindWord()}` : `New ${kindWord()}`, 'Write the questions, then say how each is marked. Students see it once you publish.', `<button class='btn' data-pv>Preview as student</button><button class='btn' data-save='Draft'>Save draft</button>`)
    + `<div class='tb'><div class='tb-main'><section class='card tb-d'><label class='fl'><span class='fl-l'>Title</span><input data-bf='title' value='${E(builder.title)}' placeholder='e.g. Measurement: practice questions' maxlength='120'></label>
<div class='tb-3'><label class='fl'><span class='fl-l'>Course</span><select data-bf='course_id'>${SCHOOL_COURSES.map(c => `<option value='${E(c.id)}'${builder.course_id === c.id ? ' selected' : ''}>${E(c.c)} · ${E(c.t)}</option>`).join('')}</select></label>
<label class='fl'><span class='fl-l'>Type</span><select data-bf='kind'>${KINDS.map(k => `<option${builder.kind === k ? ' selected' : ''}>${k}</option>`).join('')}</select></label>
<label class='fl'><span class='fl-l'>Due date <span class='opt'>optional</span></span><input type='date' data-bf='due' value='${E(builder.due)}'></label></div></section>
${TEST_QUESTIONS.map(questionCard).join('')}<button class='btn tb-add' data-aq>${icon('plus', 16)} Add question</button></div>
<aside class='card tb-s'><b>Summary</b><div class='li'><span>Questions</span><b>${TEST_QUESTIONS.length}</b></div><div class='li'><span>Total marks</span><b id='tm'>${totalMarks()}</b></div>
<label class='tb-sw'><input type='checkbox' data-bf='late' ${builder.late ? 'checked' : ''}><span>Take off 10% a day for late work</span></label>
<p class='sub'>Basics are made for every concept a student misses.</p>
<button class='btn p tb-pub' data-save='Published'>${builder.status === 'Published' ? 'Save changes' : `Publish ${kindWord()}`}</button></aside></div>`;

const refreshMarkTotals = () => {
    if ($('#tm'))
        $('#tm').textContent = totalMarks();
    TEST_QUESTIONS.forEach((_, i) => {
        const s = $('#sq' + i);
        if (s)
            s.textContent = questionMarks(i);
    });
};

document.addEventListener('input', e => {
    const t = e.target, d = t.dataset;
    if (currentPage !== 'tcreate')
        return;
    if (d.bf !== undefined && t.type !== 'checkbox')
        builder[d.bf] = t.value;
    else if (d.qx !== undefined)
        TEST_QUESTIONS[+d.qx].q = t.value;
    else if (d.qopt) {
        const [i, j] = d.qopt.split(':');
        TEST_QUESTIONS[i].options[j] = t.value;
    }
    else if (d.qc !== undefined)
        TEST_QUESTIONS[+d.qc].concept = t.value;
    else if (d.qm !== undefined)
        TEST_QUESTIONS[+d.qm].c = [['Correct option', t.value]], refreshMarkTotals();
    else if (d.cn) {
        const [i, j] = d.cn.split(':');
        TEST_QUESTIONS[i].c[j][0] = t.value;
    }
    else if (d.cm) {
        const [i, j] = d.cm.split(':');
        TEST_QUESTIONS[i].c[j][1] = t.value;
        refreshMarkTotals();
    }
});

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (currentPage !== 'tcreate')
        return;
    const keep = window.scrollY, rb = () => { $('#v-tcreate').innerHTML = pages.tcreate(); window.scrollTo(0, keep); };
    if (d.bf === 'late')
        builder.late = t.checked;
    if (d.qt !== undefined) {
        const q = TEST_QUESTIONS[+d.qt];
        q.t = t.value;
        if (q.t === 'Multiple choice') {
            q.c = [['Correct option', '1']];
            if (q.options.length < 2)
                q.options = ['', '', '', ''];
            q.answer = 0;
        }
        else if (!q.c.length || q.c[0][0] === 'Correct option') {
            q.c = [['Key idea', '2'], ['Explanation', '1']];
        }
        rb();
    }
    if (d.qans) {
        const [i, j] = d.qans.split(':');
        TEST_QUESTIONS[i].answer = +j;
        rb();
    }
    if (d.bf === 'kind')
        rb();
    if (d.ru !== undefined)
        TEST_QUESTIONS[+d.ru].r = t.checked;

});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'tcreate')
        return;
    const rb = () => {
        const y = window.scrollY;
        $('#v-tcreate').innerHTML = pages.tcreate();
        window.scrollTo(0, y);
    };
    if (t.closest('[data-aq]')) {
        TEST_QUESTIONS.push(newQuestion());
        rb();
        return;
    }
    if (x = t.closest('[data-rq]')) {
        if (TEST_QUESTIONS.length > 1) {
            TEST_QUESTIONS.splice(+x.dataset.rq, 1);
            rb();
        }
        return;
    }
    if (x = t.closest('[data-qoa]')) {
        TEST_QUESTIONS[+x.dataset.qoa].options.push('');
        rb();
        const i = +x.dataset.qoa, j = TEST_QUESTIONS[i].options.length - 1, box = document.querySelector(`[data-qopt='${i}:${j}']`);
        if (box) box.focus();
        return;
    }
    if (x = t.closest('[data-qor]')) {
        const [i, j] = x.dataset.qor.split(':').map(Number), q = TEST_QUESTIONS[i];
        q.options.splice(j, 1);
        if (q.answer === j) q.answer = 0; else if (q.answer > j) q.answer--;
        rb();
        return;
    }
    if (x = t.closest('[data-cr]')) {
        const [i, j] = x.dataset.cr.split(':').map(Number);
        TEST_QUESTIONS[i].c.splice(j, 1);
        rb();
        return;
    }
    if (x = t.closest('[data-ac]')) {
        TEST_QUESTIONS[+x.dataset.ac].c.push(['', '1']);
        rb();
        return;
    }
    if (t.closest('[data-pv]')) {
        takingTest = { preview: true, title: builder.title, questions: TEST_QUESTIONS.map(q => ({ ...q, marks: undefined })) };
        takeAnswers = {};
        showPage('theory');
        return;
    }
    if (x = t.closest('[data-save]')) {
        const status = x.dataset.save;
        if (!builder.title.trim() || !builder.course_id) {
            toast('Add a title and choose a course');
            return;
        }
        for (const [n, q] of TEST_QUESTIONS.entries()) {
            if (q.t !== 'Multiple choice') continue;
            const filled = q.options.map((o, j) => [o.trim(), j]).filter(([o]) => o);
            if (filled.length < 2) { toast(`Question ${n + 1}: write at least two options`); return; }
            if (!q.options[q.answer] || !q.options[q.answer].trim()) { toast(`Question ${n + 1}: tick the correct option`); return; }
            q.answer = filled.findIndex(([, j]) => j === q.answer);
            q.options = filled.map(([o]) => o);
        }
        const body = {
            course_id: builder.course_id, title: builder.title.trim(), kind: builder.kind, status,
            due_at: builder.due ? new Date(builder.due + 'T23:59:00').toISOString() : null,
            settings: { late_penalty: builder.late },
            questions: TEST_QUESTIONS.map(q => ({ t: q.t, q: q.q, c: q.c, r: q.r, ...(q.t === 'Multiple choice' ? { options: q.options, answer: q.answer, concept: q.concept } : {}) }))
        };
        x.disabled = true;
        const saved = await attempt(() => builder.id ? api.put('/api/tests/' + builder.id, body) : api.post('/api/tests', body), { success: status === 'Published' ? `${builder.kind || 'Assignment'} published` : 'Draft saved' });
        x.disabled = false;
        if (saved) {
            newBuilder(builder.course_id);
            await refreshData({ draw: false });
            showPage('tlist');
        }
    }
});
