// ======================================================================
// lecture.js
// Lessons: the list of lessons, and one lesson note with its highlighted
// concepts, discussion and course timeline. Opening a highlighted concept
// opens its Basics (the Basics Thread).
// ======================================================================

let lectureNoteId = null, lectureLoading = false, lectureError = '', highlightsOn = true;
// The lesson's left panel can be folded into a narrow rail for distraction-free reading.
let lessonPanelClosed = false;
try { lessonPanelClosed = localStorage.getItem('basics-lesson-panel') === 'closed'; } catch (x) { /* ignore */ }

const SKULL_SVG = `<svg viewBox='0 0 320 340' width='100%' role='img' aria-label='Front view of the human skull'><path d='M58 160C58 78 104 26 160 26s102 52 102 134v14H58z' fill='var(--sf)' stroke='var(--mu)' stroke-width='3'/><path d='M72 174h176v44c0 26-22 46-48 54h-80c-26-8-48-28-48-54z' fill='var(--sf)' stroke='var(--mu)' stroke-width='3'/><circle cx='122' cy='190' r='20' fill='var(--bg)' stroke='var(--mu)' stroke-width='3'/><circle cx='198' cy='190' r='20' fill='var(--bg)' stroke='var(--mu)' stroke-width='3'/><path d='M160 205l-12 32h24z' fill='var(--bg)' stroke='var(--mu)' stroke-width='3' stroke-linejoin='round'/><path d='M92 250c0 46 32 66 68 66s68-20 68-66' fill='none' stroke='var(--mu)' stroke-width='3'/><path d='M84 96c40-34 112-34 152 0M160 28v60' fill='none' stroke='var(--crt)' stroke-width='2.5' stroke-dasharray='6 5'/><ellipse cx='160' cy='150' rx='16' ry='8' fill='none' stroke='var(--crt)' stroke-width='2' stroke-dasharray='4 3'/></svg>`;

// Where each skull concept sits on the diagram: [concept name, left %, top %].
const SKULL_HOTSPOTS = [
    ['Cranium', 50, 17.6], ['Sutures', 35, 21], ['Foramen magnum', 50, 44], ['Facial bones', 70, 63], ['Mandible', 50, 93]
];

const conceptSlug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const curNote = () => NOTE_DATA[lectureNoteId];

// ---------------------------------------------------------------- loading
function openNote(id) {
    lectureNoteId = id;
    lectureError = '';
    loadNote(id);
    redrawLecture();
}

function loadNote(id, force) {
    if (!id || lectureLoading || (NOTE_DATA[id] && !force))
        return;
    lectureLoading = true;
    api.get('/api/notes/' + id).then(n => {
        NOTE_DATA[id] = n;
        lectureLoading = false;
        redrawLecture();
    }).catch(e => {
        lectureLoading = false;
        lectureError = e.message;
        redrawLecture();
    });
}

// Poll a note being read again until it is ready, then show its new highlights.
function watchNote(id) {
    const tick = () => api.get('/api/notes/' + id).then(n => {
        if (n.basics_status === 'processing')
            return setTimeout(tick, 4000);
        NOTE_DATA[id] = n;
        redrawLecture();
        if (typeof refreshData === 'function')
            refreshData();
    }).catch(() => setTimeout(tick, 8000));
    setTimeout(tick, 4000);
}

function redrawLecture() {
    if (currentPage === 'lecture')
        $('#v-lecture').innerHTML = pages.lecture();
}

// ---------------------------------------------------------------- the note text with highlights
// Turns the note text into paragraphs where highlighted phrases become buttons that
// open that concept's Basics. A concept is highlighted where it first appears and
// again once the reader is well past it, so long notes stay highlighted to the end.
const HIGHLIGHT_GAP = 1800;          // characters before the same concept is highlighted again

function noteArticle(note) {
    const map = note.map || {}, last = {};
    const phrases = (map.highlights || []).map(h => ({
        key: String(h.phrase || '').toLowerCase(),
        id: conceptSlug(((map.nodes || []).find(n => n.id === h.node) || {}).name || h.node)
    })).filter(h => h.key.length > 1);
    const word = ch => /[\p{L}\p{N}]/u.test(ch || '');
    let offset = 0;
    return String(note.body).split(/\n\s*\n/).map(p => p.trim()).filter(Boolean).map(p => {
        const low = p.toLowerCase(), hits = [];
        phrases.forEach(h => {
            let from = 0, i;
            while ((i = low.indexOf(h.key, from)) >= 0) {
                from = i + h.key.length;
                if (word(low[i - 1]) || word(low[from]))
                    continue;                               // part of a longer word
                hits.push({ i, end: from, id: h.id, key: h.key });
            }
        });
        hits.sort((a, b) => a.i - b.i || b.end - a.end);
        let out = '', pos = 0;
        hits.forEach(h => {
            if (h.i < pos || (last[h.key] != null && offset + h.i - last[h.key] < HIGHLIGHT_GAP))
                return;                                     // overlaps, or highlighted just before
            last[h.key] = offset + h.i;
            out += E(p.slice(pos, h.i)) + `<button class='k' data-c='${E(h.id)}'>${E(p.slice(h.i, h.end))}</button>`;
            pos = h.end;
        });
        offset += p.length + 2;
        return `<p>${out + E(p.slice(pos))}</p>`;
    }).join('');
}

// ---------------------------------------------------------------- pieces
const timelineHtml = note => {
    const row = x => `<div class='tli${x.done ? ' dn' : x.current ? ' on' : ''}' ${x.current ? '' : `data-note='${E(x.id)}' style='cursor:pointer'`}><span class='st'>${x.done ? icon('check', 12) : ''}</span><span><b style='font-size:13.5px;font-weight:${x.current ? 600 : 500}'>${E(x.title)}</b><br><span style='font-size:12px'>${x.done ? 'Completed' : x.current ? 'You are here' : x.status === 'draft' ? 'Draft' : 'Lesson'}</span></span></div>`;
    if (!note.timeline.length)
        return `<div class='th'><span>${note.kind === 'personal' ? 'MY NOTE' : 'LESSON'}</span><b>${E(note.title)}</b></div>`;
    const done = note.timeline.filter(x => x.done).length, p = Math.round(done / note.timeline.length * 100);
    const groups = [];
    note.timeline.forEach(x => {
        let g = groups.find(k => k.m === x.module);
        if (!g)
            groups.push(g = { m: x.module, items: [] });
        g.items.push(x);
    });
    return `<div class='th'><span>${E(note.course_code)}</span><b>${E(note.course_title)}</b><div class='bar'><i style='width:${p}%'></i></div><span style='display:block;margin-top:6px'>${p}% complete</span></div>${groups.map(g => `<div class='sec'>${E((g.m || 'LESSONS').toUpperCase())}</div>${g.items.map(row).join('')}`).join('')}`;
};

const highlightSwitch = (cls = '') => `<button class='hlsw${cls}' data-hl aria-pressed='${highlightsOn}' title='${highlightsOn ? 'Hide' : 'Show'} highlights'>${icon('marker', 18)}<span class='lb'>Highlights</span><span class='sw2' aria-hidden='true'><i></i></span></button>`;

const panelTools = () => `<div class='tl2-tools'><button class='tl2-btn' data-tlc aria-expanded='${!lessonPanelClosed}' aria-label='${lessonPanelClosed ? 'Show' : 'Hide'} the side panel' title='${lessonPanelClosed ? 'Show' : 'Hide'} panel'>${icon('panel', 18)}</button>${highlightSwitch()}</div>`;

// A long note read before Basics could read whole notes only has highlights at the start.
const partialNotice = note => {
    if (note.basics_status === 'processing' && note.rereading)
        return `<div class='card rd-note'><b>Reading the whole note…</b><p class='sub'>New highlights and key concepts appear here when it is done.</p></div>`;
    if (!note.map_partial || !note.can_edit)
        return '';
    return `<div class='card rd-note'><div><b>Only the start of this note is highlighted</b><p class='sub'>It was read before Basics could read long notes. Read it again to highlight it to the end.</p></div><button class='btn p' data-remap='${E(note.id)}'>Highlight the whole note</button></div>`;
};

const commentsHtml = note => note.comments.map(c => `<div style='display:flex;gap:12px;margin-top:14px'><span class='b' style='width:36px;height:36px;border-radius:50%;display:grid;place-items:center;flex:none'>${E(c.initials)}</span><div style='flex:1;background:var(--sf);border:1px solid var(--ln);border-radius:14px;padding:12px 14px'><div class='sub' style='margin-bottom:4px'>${E(c.author)}</div><div style='font-style:italic'>${E(c.body)}</div><div class='sub' style='margin-top:6px;display:flex;gap:16px'><button class='acc2' style='width:auto;margin:0;color:var(--cr);font-weight:600' data-cre='${E(c.id)}'>Reply</button><button class='acc2' style='width:auto;margin:0;color:${c.liked ? 'var(--cr)' : 'inherit'}' data-cl='${E(c.id)}' aria-pressed='${c.liked}'>Like · ${c.likes}</button></div></div></div>`).join('');

const lessonSidebar = note => {
    const cs = note.concepts, mastered = cs.filter(c => c.mastered).length, goals = (note.meta && note.meta.goals) || [];
    const flowReady = FLOWS.some(f => f.id === 'note:' + note.id && f.status === 'ready');
    return `<aside class='rs'><div class='card'><b>Key concepts</b><p class='sub' style='margin:2px 0 8px'>${mastered} of ${cs.length} mastered</p>${progressBar(cs.length ? mastered / cs.length * 100 : 0)}<div style='margin-top:10px'>${cs.map(c => `<button class='acc2' style='padding:7px 0' data-hot='${E(c.id)}'><span>${E(c.name)}</span><span class='sub'>${c.mastered ? icon('check', 14) : Math.min(c.phases_done || 0, 3) + '/3'}</span></button>`).join('') || `<p class='sub'>No key concepts yet.</p>`}</div><button class='cta' style='width:100%;margin-top:10px' data-bfn ${flowReady ? '' : 'disabled'}>${flowReady ? 'Open lesson Basics' : note.basics_status === 'processing' ? 'Basics are being built…' : 'No Basics yet'}</button></div>${goals.length ? `<div class='card'><b>Lesson goals</b>${goals.map(t => `<label class='gl'><input type='checkbox'><span>${E(t)}</span></label>`).join('')}</div>` : ''}</aside>`;
};

function lessonArticle(note) {
    const concepts = note.concepts, parts = concepts.filter(c => !c.is_anchor), diagram = note.meta && note.meta.diagram === 'skull';
    const spots = diagram ? SKULL_HOTSPOTS.map(h => [h, concepts.find(c => c.name.toLowerCase() === h[0].toLowerCase())]).filter(x => x[1]) : [];
    return `${partialNotice(note)}<article class='note${highlightsOn ? '' : ' plain'}' id='note'><h3>Introduction</h3>${noteArticle(note)}
${spots.length ? `<div class='card' style='margin:22px 0'><b>Explore the diagram</b><div class='sub'>Tap a glowing point to open its Basics.</div><div class='fig'>${SKULL_SVG}${spots.map(([h, c]) => `<button class='hot' data-hot='${E(c.id)}' aria-label='Open Basics: ${E(c.name)}' style='left:${h[1]}%;top:${h[2]}%'></button>`).join('')}</div><div class='chips' style='justify-content:center;margin-top:14px'>${concepts.map(c => `<button data-hot='${E(c.id)}'>${E(c.name)}</button>`).join('')}</div></div>` : ''}
${parts.length ? `<h3>The parts at a glance</h3><div class='grid' style='grid-template-columns:repeat(auto-fit,minmax(200px,1fr))'>${parts.map(c => `<div class='card'><b>${E(c.name)}</b><p class='sub' style='font-size:13.5px;line-height:1.6'>${E(c.summary)}</p><button class='btn' data-hot='${E(c.id)}'>Open Basics</button></div>`).join('')}</div>` : ''}
${note.map ? `<div style='margin-top:22px'>${mapView(note.map, 'How this lesson fits together')}</div>` : ''}
<div class='tip' style='margin-top:26px'><span><b>Study tip</b><br><i style='color:var(--mu)'>${E((note.meta && note.meta.tip) || 'Tap each highlighted word and explain it in your own words. Then try the mastery question to prove it.')}</i></span></div></article>`;
}

// ---------------------------------------------------------------- the lesson list (no lesson chosen)
function lessonIndex() {
    const byCourse = {};
    NOTES.forEach(n => { (byCourse[n.course_code || 'Unsorted'] = byCourse[n.course_code || 'Unsorted'] || []).push(n); });
    const rows = Object.keys(byCourse).sort().map(code => `<div class='card'><b>${E(code)}${byCourse[code][0].course_title ? ' · ' + E(byCourse[code][0].course_title) : ''}</b>${byCourse[code].map(n => `<div class='li'><div><b>${E(n.title)}</b><div class='sub'>${E(n.module || (n.kind === 'personal' ? 'Personal note' : 'Lesson'))} · ${n.concept_count} concepts${n.status === 'draft' ? ' · Draft' : ''}</div></div><button class='btn p' data-note='${E(n.id)}'>Open</button></div>`).join('')}</div>`).join('');
    return pageHeader(currentRole === 'rogue' ? 'Threads' : 'Lessons', currentRole === 'rogue' ? 'Open one of your notes and pull on any concept.' : 'Open a lesson, then tap any highlighted concept to open its Basics.') + `<div class='stack'>${rows || `<div class='card'><p class='sub' style='margin:0'>${currentRole === 'rogue' ? 'Add a note in <b>Threads</b> to get started.' : 'No lessons are published for your courses yet.'}</p></div>`}</div>`;
}

pages.lecture = () => {
    if (!lectureNoteId)
        return lessonIndex();
    const note = curNote();
    if (!note) {
        loadNote(lectureNoteId);
        return `<button class='btn' data-lessons>‹ All lessons</button><div class='card' style='margin-top:12px'>${lectureError ? E(lectureError) + `<div style='margin-top:8px'><button class='btn' data-lessons>Back</button></div>` : 'Opening the lesson…'}</div>`;
    }
    const words = String(note.body).split(/\s+/).length, i = note.timeline.findIndex(x => x.current), prev = note.timeline[i - 1], next = note.timeline[i + 1];
    const comments = note.kind === 'lesson' && ME.role !== 'rogue';
    return `<div class='lp${lessonPanelClosed ? ' tlc' : ''}'><aside class='tl2' aria-label='Lesson panel'>${panelTools()}<div class='tl2-body'>${timelineHtml(note)}</div></aside><div><div class='rp' id='rp'><i></i></div><div class='crumb'><button class='acc2' style='width:auto;margin:0;display:inline' data-lessons>Lessons</button> › ${note.course_code ? E(note.course_code) + ' › ' : ''}<b>${E(note.title)}</b></div><div class='lh' style='margin-top:12px'><span class='eb'>${E((note.module || (note.kind === 'personal' ? 'MY NOTE' : 'LESSON')).toUpperCase())}</span><h1>${E(note.title)}</h1><p class='sub' style='max-width:520px;margin:0'>${E((note.meta && note.meta.summary) || String(note.body).split(/(?<=[.!?])\s/)[0])}</p><p class='sub' style='margin:12px 0 0;font-size:13.5px'>${Math.max(1, Math.round(words / 200))} min read · ${note.concepts.length} key concepts</p>${highlightSwitch(' hl-m')}</div><div class='lc'><div>${lessonArticle(note)}<div class='nav' style='max-width:none'>${prev ? `<button class='btn' data-note='${E(prev.id)}'>${icon('left', 16)} Previous: ${E(prev.title)}</button>` : `<span></span>`}${ME.role === 'student' || ME.role === 'rogue' ? `<button class='cta' data-lc>${note.lesson_done ? 'Completed' + (next ? ' · Next lesson' : '') : 'Mark as complete' + (next ? ' and next lesson' : '')} ${icon('right', 16)}</button>` : ''}</div>${comments ? `<h3 style='margin:34px 0 6px;font-size:20px'>Lesson discussion (<span id='cmn'>${note.comments.length}</span>)</h3><textarea class='ans' id='cmt' aria-label='Add a comment' placeholder='Ask a question or share what clicked for you'></textarea><div style='margin-top:10px'><button class='btn p' data-cp>Post comment</button></div><div id='cm'>${commentsHtml(note)}</div>` : ''}</div>${lessonSidebar(note)}</div></div></div>`;
};

addEventListener('scroll', () => {
    const b = $('#rp i');
    if (b) {
        const h = document.documentElement.scrollHeight - innerHeight;
        b.style.width = (h > 0 ? Math.min(100, scrollY / h * 100) : 0) + '%';
    }
}, { passive: true });

// ---------------------------------------------------------------- clicks
document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('button.k')) {
        openConceptFromLesson(x.dataset.c);
        return;
    }
    if (currentPage !== 'lecture')
        return;
    if (x = t.closest('[data-hot]')) {
        openConceptFromLesson(x.dataset.hot);
        return;
    }
    if (t.closest('[data-bfn]')) {
        openConceptFromLesson(null);
        return;
    }
    if (x = t.closest('[data-note]')) {
        openNote(x.dataset.note);
        window.scrollTo(0, 0);
        return;
    }
    if (t.closest('[data-lessons]')) {
        lectureNoteId = null;
        redrawLecture();
        return;
    }
    if (t.closest('[data-hl]')) {
        highlightsOn = !highlightsOn;
        $('#note').classList.toggle('plain', !highlightsOn);
        document.querySelectorAll('#v-lecture [data-hl]').forEach(b => {
            b.setAttribute('aria-pressed', highlightsOn);
            b.title = (highlightsOn ? 'Hide' : 'Show') + ' highlights';
        });
        return;
    }
    if (x = t.closest('[data-tlc]')) {
        lessonPanelClosed = !lessonPanelClosed;
        try { localStorage.setItem('basics-lesson-panel', lessonPanelClosed ? 'closed' : 'open'); } catch (y) { /* ignore */ }
        x.closest('.lp').classList.toggle('tlc', lessonPanelClosed);
        x.setAttribute('aria-expanded', !lessonPanelClosed);
        x.setAttribute('aria-label', (lessonPanelClosed ? 'Show' : 'Hide') + ' the side panel');
        x.title = (lessonPanelClosed ? 'Show' : 'Hide') + ' panel';
        return;
    }
    if (x = t.closest('[data-remap]')) {
        const id = x.dataset.remap;
        if (await attempt(() => api.post(`/api/notes/${id}/generate`), { success: 'Reading the whole note…' })) {
            Object.assign(NOTE_DATA[id], { basics_status: 'processing', rereading: true });
            redrawLecture();
            watchNote(id);
        }
        return;
    }
    const note = curNote();
    if (!note)
        return;
    if (t.closest('[data-lc]')) {
        const done = !note.lesson_done;
        const ok = await attempt(() => api.post(`/api/notes/${note.id}/done`, { done }), { success: done ? 'Lesson marked complete' : 'Marked as not complete' });
        if (!ok)
            return;
        note.lesson_done = done;
        const me = note.timeline.find(y => y.current);
        if (me)
            me.done = done;
        const next = note.timeline[note.timeline.findIndex(y => y.current) + 1];
        if (done && next) {
            openNote(next.id);
            window.scrollTo(0, 0);
        }
        else {
            redrawLecture();
        }
        return;
    }
    if (t.closest('[data-cp]')) {
        const box = $('#cmt'), v = box.value.trim();
        if (!v) {
            toast('Write a comment first');
            return;
        }
        const list = await attempt(() => api.post(`/api/notes/${note.id}/comments`, { body: v }));
        if (list) {
            note.comments = list;
            redrawLecture();
        }
        return;
    }
    if (x = t.closest('[data-cl]')) {
        const list = await attempt(() => api.post(`/api/notes/${note.id}/comments/${x.dataset.cl}/like`));
        if (list) {
            note.comments = list;
            $('#cm').innerHTML = commentsHtml(note);
        }
        return;
    }
    if (x = t.closest('[data-cre]')) {
        const c = note.comments.find(y => y.id === x.dataset.cre);
        $('#cmt').value = '@' + (c ? c.initials : '') + ' ';
        $('#cmt').focus();
    }
});

// A highlighted word, a diagram point or "Open lesson Basics" was clicked.
function openConceptFromLesson(conceptId) {
    const note = curNote();
    if (!note)
        return;
    const f = FLOWS.find(y => y.id === 'note:' + note.id);
    if (!f || f.status !== 'ready') {
        toast(note.basics_status === 'processing' ? 'The Basics for this lesson are still being built' : 'This lesson has no Basics yet');
        return;
    }
    openLessonBasics(note.id, conceptId || undefined);
}
