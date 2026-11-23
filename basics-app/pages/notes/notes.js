// ======================================================================
// notes.js
// Rogue learner "My notes": add your own notes and the AI builds an
// exploded view and a Basics (with a Basics Thread) from them.
// ======================================================================

const basicsChip = n => n.basics_status === 'ready' ? `<span class='b ok'>Ready</span>` : n.basics_status === 'processing' ? `<span class='b'>Building…</span>` : n.basics_status === 'failed' ? `<span class='b' style='color:#b3261e'>Failed</span>` : `<span class='b'>No Basics yet</span>`;

pages.notes = () => pageHeader('My notes', 'Paste your own notes. Basics finds every key concept, shows how they connect, and builds a lesson Basics.') + `<div class='two'><div class='stack'><div class='card'>${inputField('Title', 'text', '', 'e.g. Photosynthesis notes').replace("<input ", "<input id='nt' maxlength='120' ")}${inputField('Subject', 'text', '', 'e.g. Biology').replace("<input ", "<input id='ns' maxlength='80' ")}<label class='fl'>Your notes<textarea class='ans' id='nb' style='min-height:200px' placeholder='Paste or type your notes here (at least a few sentences).'></textarea></label><p class='sub' style='margin:10px 0 4px'>Or load a text file (.txt or .md)</p><input type='file' id='nf' accept='.txt,.md,text/plain,text/markdown'><div style='margin-top:12px'><button class='cta' data-gn>Generate Basics</button></div><div id='nr'></div></div><div class='card'><b>Your notes</b>${NOTES.length ? NOTES.map(n => `<div class='li'><div><b>${E(n.title)}</b><div class='sub'>${E(n.subject || 'No subject')} · ${n.concept_count} key concepts</div></div>${basicsChip(n)}<span style='display:flex;gap:6px'>${n.basics_status === 'ready' ? `<button class='btn' data-open-note='${E(n.id)}'>Open thread</button><button class='btn p' data-nb='${E(n.id)}'>Open Basics</button>` : `<button class='btn' data-ng='${E(n.id)}' ${n.basics_status === 'processing' ? 'disabled' : ''}>Generate</button>`}<button class='btn' data-nd='${E(n.id)}' aria-label='Delete note'>${icon('trash', 16)}</button></span></div>`).join('') : `<p class='sub'>No notes yet. Add your first note on the left.</p>`}</div></div><div class='card hero'><b>How it works</b><p class='sub'>The AI maps every element in your note around its main concept. Tap any concept to open its Basics: what it is, how it connects, how it is used, and a mastery question.</p></div></div>`;

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (currentPage !== 'notes')
        return;
    if (t.closest('[data-gn]')) {
        const title = $('#nt').value.trim(), body = $('#nb').value.trim(), subject = $('#ns').value.trim();
        if (!title || !body) {
            toast('Add a title and your notes first');
            return;
        }
        const btn = t.closest('[data-gn]');
        btn.disabled = true;
        const r = await attempt(() => api.post('/api/notes', { title, body, subject, generate: true }), { success: 'Building your Basics…' });
        btn.disabled = false;
        if (r)
            await refreshData();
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
    if (x = t.closest('[data-nb]')) {
        openLessonBasics(x.dataset.nb);
        return;
    }
    if (x = t.closest('[data-open-note]')) {
        showPage('lecture');
        openNote(x.dataset.openNote);
    }
});

document.addEventListener('change', e => {
    const f = e.target;
    if (f.id !== 'nf' || !f.files || !f.files[0])
        return;
    const file = f.files[0];
    if (file.size > 500000) {
        toast('That file is too large (500 KB at most)');
        return;
    }
    const reader = new FileReader();
    reader.onload = () => {
        $('#nb').value = String(reader.result).slice(0, 20000);
        if (!$('#nt').value)
            $('#nt').value = file.name.replace(/\.[^.]+$/, '');
    };
    reader.readAsText(file);
});
