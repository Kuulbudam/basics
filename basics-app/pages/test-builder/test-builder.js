// ======================================================================
// test-builder.js
// Instructor test builder: questions, marking criteria, multiple-choice
// options, and saving or publishing the test.
// ======================================================================

const QUESTION_TYPES = ['Calculation', 'Theory', 'Multiple choice'];
const newQuestion = () => ({ t: 'Theory', q: '', c: [['Key idea', '2'], ['Explanation', '1']], r: false, options: [], answer: 0, concept: '' });

let builder = { id: null, title: '', course_id: '', kind: 'Test', due: '', late: true, status: 'Draft' };
let TEST_QUESTIONS = [newQuestion()];

const questionMarks = i => TEST_QUESTIONS[i].c.reduce((a, c) => a + (+c[1] || 0), 0), totalMarks = () => TEST_QUESTIONS.reduce((a, _, i) => a + questionMarks(i), 0);

function newBuilder(courseId) {
    builder = { id: null, title: '', course_id: courseId || (SCHOOL_COURSES[0] || {}).id || '', kind: 'Test', due: '', late: true, status: 'Draft' };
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

const questionCard = (q, i) => `<div class='card'><div class='row' style='justify-content:space-between;align-items:center'><b>Question ${i + 1}</b><span><select class='ci' data-qt='${i}' aria-label='Question type'>${QUESTION_TYPES.map(t => `<option${t === q.t ? ' selected' : ''}>${t}</option>`).join('')}</select> <button class='btn' data-rq='${i}'>Remove</button></span></div><textarea class='ans' data-qx='${i}' aria-label='Question ${i + 1}' placeholder='Write the question'>${E(q.q)}</textarea>${q.t === 'Multiple choice' ? `<div style='margin-top:12px'><label class='fl'>Options (one per line)<textarea class='ans' data-qo='${i}' style='min-height:90px' placeholder='Joule&#10;Watt&#10;Newton'>${E(q.options.join('\n'))}</textarea></label><div class='row'><label class='fl'>Correct option<select class='ci' data-qk='${i}'>${q.options.map((o, j) => `<option value='${j}'${q.answer === j ? ' selected' : ''}>${'ABCDEFGH'[j]}. ${E(o)}</option>`).join('') || '<option>Add options first</option>'}</select></label><label class='fl'>Concept it tests<input data-qc='${i}' value='${E(q.concept)}' placeholder='e.g. Units' maxlength='80'></label><label class='fl'>Marks<input class='score' data-qm='${i}' value='${E((q.c[0] || ['', '1'])[1])}' aria-label='Marks'></label></div><p class='sub'>If a student misses this, Basics builds a Basics for this concept.</p></div>` : `<div style='margin-top:12px'><b style='font-size:13px'>Marking criteria</b>${q.c.map((c, j) => `<div class='row' style='margin-top:8px;flex-wrap:nowrap'><input class='ci' data-cn='${i}:${j}' value='${E(c[0])}' aria-label='Criterion'><input class='score' data-cm='${i}:${j}' value='${E(c[1])}' aria-label='Marks'></div>`).join('')}<div class='row' style='justify-content:space-between;align-items:center;margin-top:10px'><button class='btn' data-ac='${i}'>Add criterion</button><span class='sub'>Question total: <b id='sq${i}'>${questionMarks(i)}</b> marks</span></div><div class='li'><label for='ru${i}'>Bonus mark if only the final step is wrong</label><input id='ru${i}' type='checkbox' data-ru='${i}' ${q.r ? 'checked' : ''}></div></div>`}</div>`;

pages.tcreate = () => pageHeader(builder.id ? 'Edit test' : 'New test', 'Add questions one at a time and set the marking criteria for each.', `<button class='btn' data-pv>Preview as student</button> <button class='btn' data-save='Draft'>Save draft</button>`) + `<div class='two'><div class='stack'><div class='card'><div class='row'><label class='fl'>Title<input data-bf='title' value='${E(builder.title)}' placeholder='e.g. GET 201 Theory Test 2' maxlength='120'></label><label class='fl'>Course<select class='ci' data-bf='course_id'>${SCHOOL_COURSES.map(c => `<option value='${E(c.id)}'${builder.course_id === c.id ? ' selected' : ''}>${E(c.c)}: ${E(c.t)}</option>`).join('')}</select></label><label class='fl'>Type<select class='ci' data-bf='kind'>${['Test', 'Quiz'].map(k => `<option${builder.kind === k ? ' selected' : ''}>${k}</option>`).join('')}</select></label><label class='fl'>Due date<input type='date' data-bf='due' value='${E(builder.due)}'></label></div></div>${TEST_QUESTIONS.map(questionCard).join('')}<button class='btn' data-aq style='justify-self:start'>+ Add question</button></div><div class='stack'><div class='card'><b>Summary</b><div class='li'><span>Questions</span><b>${TEST_QUESTIONS.length}</b></div><div class='li'><span>Total marks</span><b id='tm'>${totalMarks()}</b></div><div class='li'><label for='t1'>Deduct 10% per day for late work</label><input id='t1' type='checkbox' data-bf='late' ${builder.late ? 'checked' : ''}></div><div class='li'><label for='t2'>Generate a Basics for every missed concept</label><input id='t2' type='checkbox' checked disabled></div><button class='cta' style='width:100%;margin-top:10px' data-save='Published'>${builder.status === 'Published' ? 'Save changes' : 'Publish test'}</button></div></div></div>`;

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
    else if (d.qo !== undefined)
        TEST_QUESTIONS[+d.qo].options = t.value.split('\n').map(s => s.trim()).filter(Boolean);
    else if (d.qc !== undefined)
        TEST_QUESTIONS[+d.qc].concept = t.value;
    else if (d.qm !== undefined)
        TEST_QUESTIONS[+d.qm].c = [['Correct option', t.value]];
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
                q.options = ['', ''].map((_, k) => 'Option ' + 'AB'[k]);
        }
        else if (!q.c.length || q.c[0][0] === 'Correct option') {
            q.c = [['Key idea', '2'], ['Explanation', '1']];
        }
        rb();
    }
    if (d.qk !== undefined)
        TEST_QUESTIONS[+d.qk].answer = +t.value;
    if (d.ru !== undefined)
        TEST_QUESTIONS[+d.ru].r = t.checked;
    if (d.qo !== undefined)
        rb();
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
    if (x = t.closest('[data-ac]')) {
        TEST_QUESTIONS[+x.dataset.ac].c.push(['New criterion', '1']);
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
        const body = {
            course_id: builder.course_id, title: builder.title.trim(), kind: builder.kind, status,
            due_at: builder.due ? new Date(builder.due + 'T23:59:00').toISOString() : null,
            settings: { late_penalty: builder.late },
            questions: TEST_QUESTIONS.map(q => ({ t: q.t, q: q.q, c: q.c, r: q.r, ...(q.t === 'Multiple choice' ? { options: q.options, answer: q.answer, concept: q.concept } : {}) }))
        };
        x.disabled = true;
        const saved = await attempt(() => builder.id ? api.put('/api/tests/' + builder.id, body) : api.post('/api/tests', body), { success: status === 'Published' ? 'Test published' : 'Draft saved' });
        x.disabled = false;
        if (saved) {
            newBuilder(builder.course_id);
            await refreshData({ draw: false });
            showPage('tlist');
        }
    }
});
