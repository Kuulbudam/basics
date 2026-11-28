// ======================================================================
// lesson-content.js
// Instructor lesson editor: write a lesson note, publish it, and generate
// its Basics (the exploded view and every concept's four stages).
// ======================================================================

let openCourseId = null, editingNote = null;   // editingNote: { id|null, title, module, body, goals, status }

const blankNote = () => ({ id: null, title: '', module: '', body: '', goals: '', status: 'draft' });

pages.content = () => {
    const course = courseById(openCourseId) || SCHOOL_COURSES[0];
    if (!course)
        return pageHeader('Lessons', 'You have no courses yet.');
    openCourseId = course.id;
    const list = notesOf(course), ed = editingNote || blankNote();
    const chip = n => `<span class='b${n.status === 'published' ? ' ok' : ''}'>${n.status === 'published' ? 'Published' : 'Draft'}</span> ${basicsChip(n)}`;
    return pageHeader(`${E(course.c)}: Lessons`, `Lectures › ${E(course.c)} › ${E(course.t)}`, `<button class='cta' data-nl>New lesson</button>`) + `<div class='two'><div class='stack'><div class='card'><b>${E(course.t)}</b> <span class='sub'>${list.length} lessons</span>${list.map(n => `<div class='li'><div style='flex:1'><b>${E(n.title)}</b><div class='sub'>${E(n.module || 'No module')} · ${n.concept_count} key concepts</div><div style='margin-top:4px'>${chip(n)}</div></div><span style='display:flex;gap:6px;flex-wrap:wrap'><button class='btn' data-pv='${E(n.id)}'>Preview</button><button class='btn' data-gb='${E(n.id)}' ${n.basics_status === 'processing' ? 'disabled' : ''}>${n.basics_status === 'ready' ? 'Rebuild Basics' : 'Generate Basics'}</button><button class='btn' data-le='${E(n.id)}' aria-label='Edit lesson'>${icon('edit', 16)}</button><button class='btn' data-ld='${E(n.id)}' aria-label='Delete lesson'>${icon('trash', 16)}</button></span></div>`).join('') || `<p class='sub'>No lessons yet. Write the first one below.</p>`}</div>
<div class='card'><b>${ed.id ? 'Edit lesson' : 'New lesson'}</b>${inputField('Title', 'text', E(ed.title), 'e.g. The Human Skull').replace("<input ", "<input id='lt-title' maxlength='120' ")}${inputField('Module', 'text', E(ed.module), 'e.g. Module 4: The Skeletal System').replace("<input ", "<input id='lt-module' maxlength='120' ")}<label class='fl'>Lesson note<p class='sub' style='margin:8px 0 4px'>Write the lesson, or load it from a file (PDF, .txt or .md)</p><input type='file' id='lf' accept='.pdf,.txt,.md,application/pdf,text/plain,text/markdown' aria-label='Load lesson from a file'><textarea class='ans' id='lt' style='min-height:200px' aria-label='Lesson content' placeholder='Write the lesson here. Key concepts are found automatically.'>${E(ed.body)}</textarea></label><label class='fl'>Lesson goals (one per line)<textarea class='ans' id='lt-goals' style='min-height:70px' placeholder='Name the six key parts'>${E(ed.goals)}</textarea></label><div class='row' style='justify-content:space-between;margin-top:12px'><label class='sub'><input type='checkbox' id='lt-gen' checked> Generate a Basics from this note</label><span style='display:flex;gap:8px'><button class='btn' data-ls='draft'>Save draft</button><button class='cta' data-ls='published'>${ed.id ? 'Save and publish' : 'Publish'}</button></span></div>${ed.id ? `<p class='sub'>Changing the text clears the old Basics, so it is rebuilt when you save.</p>` : ''}</div></div><div class='card'><b>How lessons become Basics</b><p class='note2'>The AI maps every element of the note around its main concept, highlights each key concept in the text, and writes four stages for each: Concept, Understanding, Implementation, and a Mastery question.</p><p class='sub'>Students see a lesson once it is published.</p></div></div>`;
};

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'content')
        return;
    const course = courseById(openCourseId);
    if (t.closest('[data-nl]')) {
        editingNote = null;
        redraw();
        $('#lt-title').focus();
        return;
    }
    if (x = t.closest('[data-le]')) {
        const note = await attempt(() => api.get('/api/notes/' + x.dataset.le));
        if (!note)
            return;
        editingNote = { id: note.id, title: note.title, module: note.module, body: note.body, goals: ((note.meta || {}).goals || []).join('\n'), status: note.status, orig: note.body };
        redraw();
        window.scrollTo(0, document.body.scrollHeight);
        return;
    }
    if (x = t.closest('[data-pv]')) {
        showPage('lecture');
        openNote(x.dataset.pv);
        return;
    }
    if (x = t.closest('[data-gb]')) {
        if (await attempt(() => api.post(`/api/notes/${x.dataset.gb}/generate`), { success: 'Building the Basics…' }))
            await refreshData();
        return;
    }
    if (x = t.closest('[data-ld]')) {
        if (confirm('Delete this lesson and its Basics?') && await attempt(() => api.del('/api/notes/' + x.dataset.ld), { success: 'Lesson deleted' })) {
            editingNote = null;
            await refreshData();
        }
        return;
    }
    if (x = t.closest('[data-ls]')) {
        const title = $('#lt-title').value.trim(), body = $('#lt').value.trim(), module = $('#lt-module').value.trim();
        const goals = $('#lt-goals').value.split('\n').map(s => s.trim()).filter(Boolean), gen = $('#lt-gen').checked, status = x.dataset.ls;
        if (!title || !body) {
            toast('Add a title and write the lesson first');
            return;
        }
        const ed = editingNote || blankNote();
        x.disabled = true;
        let ok;
        if (ed.id) {
            ok = await attempt(() => api.put('/api/notes/' + ed.id, { title, body, module, status, meta: { goals } }));
            if (ok && gen && (ok.basics_status === 'none'))
                ok = await attempt(() => api.post(`/api/notes/${ed.id}/generate`));
        }
        else {
            ok = await attempt(() => api.post('/api/notes', { title, body, module, status, course_id: course.id, subject: course.t, meta: { goals }, generate: gen }));
        }
        x.disabled = false;
        if (ok) {
            toast(status === 'published' ? 'Lesson published' : 'Draft saved');
            editingNote = null;
            await refreshData();
        }
    }
});


document.addEventListener('change', async e => {
    const f = e.target;
    if (f.id !== 'lf' || !f.files || !f.files[0])
        return;
    await importNoteFile(f.files[0], '#lt', '#lt-title');
    f.value = '';
});
