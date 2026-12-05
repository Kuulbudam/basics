// ======================================================================
// my-courses.js
// Rogue learner "My courses": the courses they are studying, each holding
// their notes and the test scripts they uploaded. Two pages:
//   lcourses  the list (and the "Add course" form)
//   lcourse   one course: its notes, its scripts, add a note, upload a script
// Server: /api/learner/courses, /api/notes (learner_course_id), /api/learner/scripts
// ======================================================================

let learnerCourseId = null, addingCourse = false, editingCourse = false, addingNote = false;

// ---- Shared pieces (also used by the Threads and Upload scripts pages) ----
const learnerCourseLabel = c => c ? (c.code ? c.code + ' ' + c.title : c.title) : 'Unsorted';

const learnerCourseSelect = (id, selected, label = 'Course') => `<label class='fl'>${label}<select class='ci' id='${id}'><option value=''>No course (unsorted)</option>${LEARNER_COURSES.map(c => `<option value='${E(c.id)}'${c.id === selected ? ' selected' : ''}>${E(learnerCourseLabel(c))}</option>`).join('')}</select></label>`;

const scriptChip = s => s.status === 'ready' ? `<span class='b ok'>Basics ready</span>` : s.status === 'failed' ? `<span class='b' style='color:#e5484d'>Could not read</span>` : `<span class='b'>Reading your script…</span>`;

const scriptRow = s => `<div class='li rl'><div class='rl-t'><b>${E(s.title)}</b><div class='sub'>${E(s.course_code || learnerCourseLabel(null))} · ${s.pages} page${s.pages === 1 ? '' : 's'} · ${fmtDay(s.created_at)}${s.status === 'ready' ? ` · ${s.missed_count ? s.missed_count + ' missed concept' + (s.missed_count === 1 ? '' : 's') : 'no missed concepts'}` : ''}</div>${s.status === 'failed' && s.error ? `<div class='sub' style='color:#e5484d'>${E(s.error)}</div>` : ''}</div><span class='rl-a'>${scriptChip(s)}${s.status === 'ready' ? `<button class='btn' data-ls-open='${E(s.id)}'>Open Basics</button>` : s.status === 'failed' ? `<button class='btn' data-ls-retry='${E(s.id)}'>Retry</button>` : ''}<button class='btn' data-ls-del='${E(s.id)}' aria-label='Delete script'>${icon('trash', 16)}</button></span></div>`;

const learnerNoteRow = n => `<div class='li rl'><div class='rl-t'><b>${E(n.title)}</b><div class='sub'>${fmtDay(n.created_at || n.updated_at)}${n.concept_count ? ` · ${n.concept_count} key concepts` : ''}</div></div><span class='rl-a'>${basicsChip(n)}<button class='btn' data-open-note='${E(n.id)}'>Open</button></span></div>`;

const noteForm = presetCourse => `<div class='card'><b>Add a note</b><p class='sub' style='margin:4px 0 12px'>Type or paste it, or load a PDF or text file. Basics finds the key concepts and builds a lesson Basics.</p>${presetCourse === undefined ? learnerCourseSelect('ln-course', '') : `<input type='hidden' id='ln-course' value='${E(presetCourse || '')}'>`}<label class='fl'>Title<input id='ln-title' maxlength='120' placeholder='e.g. Newton’s laws'></label><label class='fl'>Note<textarea class='ans' id='ln-body' style='min-height:150px' placeholder='Write or paste your note (at least a few sentences)'></textarea></label><input type='file' id='ln-file' accept='.pdf,.txt,.md,application/pdf,text/plain,text/markdown' aria-label='Load a note from a file'><div class='row' style='margin-top:14px;justify-content:flex-end;gap:8px'><button class='btn' data-ln-cancel>Cancel</button><button class='btn p' data-ln-save>Save and build Basics</button></div></div>`;

const openScriptBasics = id => {
    const f = FLOWS.find(x => x.id === 'script:' + id);
    if (!f) {
        toast('This Basics is not ready yet');
        return;
    }
    startFlow(f.id);
};

// ---- Pages ----
pages.lcourses = () => pageHeader('My courses', 'The courses you are studying. Keep your notes and test scripts in each one.', `<button class='cta' data-lc-add>${icon('plus', 16)} Add course</button>`)
    + (addingCourse ? `<div class='card' style='margin-bottom:14px'><b>Add a course</b><div class='row' style='margin-top:12px;align-items:flex-end'><label class='fl'>Course code (optional)<input id='lc-code' maxlength='20' placeholder='e.g. CHM 101'></label><label class='fl' style='flex:2 1 260px'>Course name<input id='lc-title' maxlength='120' placeholder='e.g. General Chemistry'></label><span style='display:flex;gap:8px;margin-bottom:12px'><button class='btn' data-lc-add>Cancel</button><button class='btn p' data-lc-save>Save course</button></span></div></div>` : '')
    + (LEARNER_COURSES.length
        ? `<div class='grid lcourse-grid'>${LEARNER_COURSES.map(c => `<div class='card'><div class='row' style='justify-content:space-between;align-items:center'><span class='sqb' style='width:40px;height:40px'></span><span class='sub'>${c.note_count} note${c.note_count === 1 ? '' : 's'} · ${c.script_count} script${c.script_count === 1 ? '' : 's'}</span></div><div class='cc3-code' style='margin-top:14px'>${E(c.code || c.title)}</div><p class='sub' style='margin:2px 0 14px'>${E(c.code ? c.title : 'Your course')}</p><div class='row' style='gap:8px'><button class='btn p' data-lc-open='${E(c.id)}'>Open course</button><button class='btn' data-ls-for='${E(c.id)}'>Upload script</button></div></div>`).join('')}</div>`
        : `<div class='card'><b>No courses yet</b><p class='sub'>Add the courses you are studying, then put your notes and test scripts in them.</p><button class='cta' data-lc-add>${icon('plus', 16)} Add your first course</button></div>`);

pages.lcourse = () => {
    const c = learnerCourse(learnerCourseId);
    if (!c)
        return `<div class='crumb'><button class='btn' data-v='lcourses'>${icon('left', 14)} My courses</button></div><div class='card'><p class='sub'>That course was removed.</p></div>`;
    const notes = NOTES.filter(n => n.learner_course_id === c.id), scripts = LEARNER_SCRIPTS.filter(s => s.course_id === c.id);
    return `<div class='crumb'><button class='btn' data-v='lcourses'>${icon('left', 14)} My courses</button></div>`
        + pageHeader(E(c.code || c.title), E(c.code ? c.title : 'Your course'), `<button class='btn' data-lc-edit>${icon('edit', 16)} Edit</button> <button class='btn' data-ls-for='${E(c.id)}'>${icon('upload', 16)} Upload a test script</button> <button class='cta' data-ln-add>${icon('plus', 16)} Add note</button>`)
        + (editingCourse ? `<div class='card' style='margin-bottom:14px'><b>Edit course</b><div class='row' style='margin-top:12px;align-items:flex-end'><label class='fl'>Course code<input id='lc-code' maxlength='20' value='${E(c.code)}'></label><label class='fl' style='flex:2 1 260px'>Course name<input id='lc-title' maxlength='120' value='${E(c.title)}'></label><span style='display:flex;gap:8px;margin-bottom:12px'><button class='btn' data-lc-del>${icon('trash', 16)} Remove course</button><button class='btn' data-lc-edit>Cancel</button><button class='btn p' data-lc-update>Save</button></span></div><p class='sub' style='margin:0'>Removing a course keeps its notes and scripts. They move to Unsorted.</p></div>` : '')
        + `<div class='two'><div class='stack'>${addingNote ? noteForm(c.id) : ''}<div class='card'><div class='row' style='justify-content:space-between;align-items:center'><b>Notes</b><span class='sub'>${notes.length}</span></div>${notes.length ? notes.map(learnerNoteRow).join('') : `<p class='sub' style='margin-top:10px'>No notes yet. Add your first note to get a lesson Basics.</p>`}</div></div>
<div class='stack'><div class='card'><div class='row' style='justify-content:space-between;align-items:center'><b>Test scripts</b><span class='sub'>${scripts.length}</span></div>${scripts.length ? scripts.map(scriptRow).join('') : `<p class='sub' style='margin-top:10px'>Upload a test you wrote to find the concepts behind your mistakes.</p>`}</div><div class='card hero'><b>Got a test back?</b><p class='sub'>Upload the pages and Basics finds the first wrong step in each answer.</p><button class='btn' data-ls-for='${E(c.id)}'>Upload a test script</button></div></div></div>`;
};

// ---- Saving a note (from a course page or the Threads page) ----
async function saveLearnerNote(btn) {
    const title = $('#ln-title').value.trim(), body = $('#ln-body').value.trim(), courseId = $('#ln-course').value || null;
    if (!title) {
        toast('Give the note a title');
        return false;
    }
    if (body.length < 40) {
        toast('Write a little more (at least a few sentences)');
        return false;
    }
    const course = learnerCourse(courseId);
    btn.disabled = true;
    const r = await attempt(() => api.post('/api/notes', { title, body, learner_course_id: courseId, subject: course ? course.title : '', generate: true }), { success: 'Note saved. Building its Basics…' });
    btn.disabled = false;
    if (!r)
        return false;
    addingNote = false;
    await refreshData();
    return true;
}

// ---- Clicks shared by the learner pages ----
document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (!['lcourses', 'lcourse', 'notes', 'lscripts'].includes(currentPage))
        return;
    if (x = t.closest('[data-ls-open]'))
        return openScriptBasics(x.dataset.lsOpen);
    if (x = t.closest('[data-ls-retry]')) {
        if (await attempt(() => api.post(`/api/learner/scripts/${x.dataset.lsRetry}/retry`), { success: 'Reading it again…' }))
            await refreshData();
        return;
    }
    if (x = t.closest('[data-ls-del]')) {
        if (confirm('Delete this script and its Basics?') && await attempt(() => api.del(`/api/learner/scripts/${x.dataset.lsDel}`), { success: 'Script deleted' }))
            await refreshData();
        return;
    }
    if (x = t.closest('[data-ls-for]')) {
        learnerScriptCourse = x.dataset.lsFor;
        showPage('lscripts');
        return;
    }
    if (x = t.closest('[data-open-note]')) {
        showPage('lecture');
        openNote(x.dataset.openNote);
        return;
    }
    if (t.closest('[data-ln-add]')) {
        addingNote = !addingNote;
        redraw();
        if (addingNote)
            $('#ln-title').focus();
        return;
    }
    if (t.closest('[data-ln-cancel]')) {
        addingNote = false;
        redraw();
        return;
    }
    if (x = t.closest('[data-ln-save]')) {
        await saveLearnerNote(x);
        return;
    }
    if (currentPage === 'notes')
        return;
    // ---- course list / course page
    if (t.closest('[data-lc-add]')) {
        addingCourse = !addingCourse;
        redraw();
        if (addingCourse)
            $('#lc-code').focus();
        return;
    }
    if (x = t.closest('[data-lc-save]')) {
        const title = $('#lc-title').value.trim(), code = $('#lc-code').value.trim();
        if (!title) {
            toast('Add the course name');
            return;
        }
        x.disabled = true;
        const r = await attempt(() => api.post('/api/learner/courses', { code, title }), { success: 'Course added' });
        x.disabled = false;
        if (!r)
            return;
        addingCourse = false;
        await refreshData({ draw: false });
        learnerCourseId = r.id;
        showPage('lcourse');
        return;
    }
    if (x = t.closest('[data-lc-open]')) {
        learnerCourseId = x.dataset.lcOpen;
        addingNote = editingCourse = false;
        showPage('lcourse');
        return;
    }
    if (t.closest('[data-lc-edit]')) {
        editingCourse = !editingCourse;
        redraw();
        return;
    }
    if (x = t.closest('[data-lc-update]')) {
        const title = $('#lc-title').value.trim(), code = $('#lc-code').value.trim();
        if (!title) {
            toast('Add the course name');
            return;
        }
        if (await attempt(() => api.put(`/api/learner/courses/${learnerCourseId}`, { code, title }), { success: 'Course saved' })) {
            editingCourse = false;
            await refreshData();
        }
        return;
    }
    if (t.closest('[data-lc-del]')) {
        if (!confirm('Remove this course? Its notes and scripts are kept and move to Unsorted.'))
            return;
        if (await attempt(() => api.del(`/api/learner/courses/${learnerCourseId}`), { success: 'Course removed' })) {
            editingCourse = false;
            await refreshData({ draw: false });
            showPage('lcourses');
        }
    }
});

// Loading a note from a file fills the form (PDFs are read on the server).
document.addEventListener('change', async e => {
    const f = e.target;
    if (f.id !== 'ln-file' || !f.files || !f.files[0])
        return;
    await importNoteFile(f.files[0], '#ln-body', '#ln-title');
    f.value = '';
});
