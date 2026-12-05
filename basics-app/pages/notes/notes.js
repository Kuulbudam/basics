// ======================================================================
// notes.js
// Rogue learner "Threads": every note they have added, as cards. Filter by
// course, open a note to read it and follow its concepts (the lecture page),
// or add a new note. The AI builds an exploded view and a Basics from each.
// ======================================================================

let threadFilter = 'all';

const basicsChip = n => n.basics_status === 'ready' ? `<span class='b ok'>Ready</span>` : n.basics_status === 'processing' ? `<span class='b'>Finding key concepts…</span>` : n.basics_status === 'failed' ? `<span class='b' style='color:#e5484d'>Failed</span>` : `<span class='b'>No Basics yet</span>`;

const noteCard = n => {
    const course = learnerCourse(n.learner_course_id);
    return `<div class='card rnc'><span class='row' style='justify-content:space-between;align-items:center'><span class='b'>${E(course ? (course.code || course.title) : 'Unsorted')}</span>${basicsChip(n)}</span>
<button class='rnc-open' data-open-note='${E(n.id)}'><b class='rnc-t'>${E(n.title)}</b><span class='sub rnc-x'>${n.concept_count ? `${n.concept_count} key concepts` : n.basics_status === 'processing' ? 'Basics is reading this note.' : 'Open it to read and follow its concepts.'}</span></button>
<span class='row rnc-foot'><span class='sub'>${fmtDay(n.created_at || n.updated_at)}</span><span style='display:flex;gap:6px'>${n.basics_status === 'ready' ? `<button class='btn' data-nb='${E(n.id)}'>Open Basics</button>` : `<button class='btn' data-ng='${E(n.id)}' ${n.basics_status === 'processing' ? 'disabled' : ''}>Build Basics</button>`}<button class='btn' data-nd='${E(n.id)}' aria-label='Delete note'>${icon('trash', 16)}</button></span></span></div>`;
};

pages.notes = () => {
    const shown = NOTES.filter(n => threadFilter === 'all' || (threadFilter === 'none' ? !n.learner_course_id : n.learner_course_id === threadFilter));
    const chip = (id, label) => `<button class='${threadFilter === id ? 'on2' : ''}' data-tf='${E(id)}'>${E(label)}</button>`;
    return pageHeader('Threads', 'Your notes. Open one to read it and follow its concepts.', `<button class='cta' data-ln-add>${icon('plus', 16)} New note</button>`)
        + (addingNote ? `<div style='margin-bottom:14px'>${noteForm()}</div>` : '')
        + `<div class='chips' style='margin-bottom:16px'>${chip('all', 'All courses')}${LEARNER_COURSES.map(c => chip(c.id, c.code || c.title)).join('')}${NOTES.some(n => !n.learner_course_id) ? chip('none', 'Unsorted') : ''}</div>`
        + (shown.length
            ? `<div class='grid rnc-grid'>${shown.map(noteCard).join('')}</div>`
            : `<div class='card'><b>${NOTES.length ? 'No notes in this course yet' : 'No notes yet'}</b><p class='sub'>Add a note and Basics maps every key concept in it, then builds a lesson Basics.</p><button class='cta' data-ln-add>${icon('plus', 16)} Add a note</button></div>`);
};

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'notes')
        return;
    if (x = t.closest('[data-tf]')) {
        threadFilter = x.dataset.tf;
        redraw();
        return;
    }
    if (x = t.closest('[data-ng]')) {
        if (await attempt(() => api.post(`/api/notes/${x.dataset.ng}/generate`), { success: 'Building your Basics…' }))
            await refreshData();
        return;
    }
    if (x = t.closest('[data-nd]')) {
        if (confirm('Delete this note and its Basics?') && await attempt(() => api.del(`/api/notes/${x.dataset.nd}`), { success: 'Note deleted' }))
            await refreshData();
        return;
    }
    if (x = t.closest('[data-nb]'))
        openLessonBasics(x.dataset.nb);
});
