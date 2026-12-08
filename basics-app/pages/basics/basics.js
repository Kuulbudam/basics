// ======================================================================
// basics.js
// Basics: the list of everything a learner can study, and the flow for one
// Basics. Each concept is explained by the AI engine in four stages:
//   1 Concept         what it is, defined in full
//   2 Understanding   how it relates to other elements, and what it does
//                     inside and outside the topic
//   3 Implementation  how it is, or could be, manipulated in other systems
//                     and in this note or question
//   then a Mastery question: a real scenario with the element removed. The
//   learner fixes the system and proves how the element fixes it.
// ======================================================================

let inBasicsFlow = false, openBasicsRow = 0, masteryOpen = false;
let basicsFlowId = null, basicsConceptId = null, phaseIndex = 0, basicsLoading = false, basicsError = '';
const masteryResults = {};    // unit id -> latest grade, kept while the page is open

const curFlow = () => FLOWS.find(f => f.id === basicsFlowId);
const curConcept = () => (curFlow() || { concepts: [] }).concepts.find(c => c.id === basicsConceptId);
const flowPercent = f => f.concepts.length ? Math.round(f.concepts.reduce((a, c) => a + Math.min(c.phases_done || 0, 3), 0) / (f.concepts.length * 3) * 100) : 0;
const flowAllDone = f => f.concepts.length > 0 && f.concepts.every(c => (c.phases_done || 0) >= 3);
const loadedUnits = f => f.concepts.filter(c => c.unit_id && UNITS[c.unit_id]);

// ---------------------------------------------------------------- loading
// Make sure the unit for a concept is loaded. Notes may build it on demand.
async function ensureUnit(flow, concept) {
    if (concept.unit_id && UNITS[concept.unit_id])
        return UNITS[concept.unit_id];
    let payload;
    if (concept.unit_id) {
        payload = await api.get('/api/basics/units/' + concept.unit_id);
    }
    else {
        const trail = flow.kind === 'note' ? [...(basicsTrail[flow.id] || [])] : [];
        payload = await api.post(`/api/notes/${flow.ref_id}/thread`, { concept: concept.name, trail });
        concept.unit_id = payload.unit.unit_id;
    }
    UNITS[payload.unit.unit_id] = payload;
    concept.phases_done = payload.progress.phases_done;
    concept.mastered = payload.progress.mastered;
    return payload;
}

const basicsTrail = {};    // flow id -> names of the concepts opened so far (the Basics Thread)

// Load what the screen needs, then draw again.
function loadCurrent() {
    const f = curFlow(), c = curConcept();
    if (!f || !c || basicsLoading || (c.unit_id && UNITS[c.unit_id]))
        return;
    basicsLoading = true;
    basicsError = '';
    ensureUnit(f, c).then(() => { basicsLoading = false; redrawBasics(); }).catch(e => {
        basicsLoading = false;
        basicsError = e.message;
        redrawBasics();
    });
}

function loadForMastery() {
    const f = curFlow();
    if (!f || basicsLoading)
        return;
    const missing = f.concepts.filter(c => !(c.unit_id && UNITS[c.unit_id]));
    if (!missing.length)
        return;
    basicsLoading = true;
    // One at a time: firing them all at once only runs into the AI's rate limit.
    missing.reduce((chain, c) => chain.then(() => ensureUnit(f, c)), Promise.resolve()).then(() => { basicsLoading = false; redrawBasics(); }).catch(e => {
        basicsLoading = false;
        basicsError = e.message;
        redrawBasics();
    });
}

function redrawBasics() {
    if (currentPage === 'basics') {
        $('#v-basics').innerHTML = pages.basics();
    }
}

// ---------------------------------------------------------------- the four stages as screens
const li = x => `<li>${E(x)}</li>`;
const list = a => a && a.length ? `<ul class='bl'>${a.map(li).join('')}</ul>` : '';

function phaseContent(flow, concept, u) {
    const cs = u.concept_stage, us = u.understanding_stage, im = u.implementation_stage;
    const where = flow.kind === 'note' ? 'note' : 'question';
    const first = (us.relationships[0] || {}).element || (u.up || 'the wider topic');
    return [
        {
            t: 'Phase 1: The Concept', intro: cs.definition, parts: [
                ['How it works', cs.how_it_works],
                ['Essential properties', cs.essential_properties.join('; ')],
                ['How it appears here', u.ctx],
                ['Where it sits', u.up ? 'Part of ' + u.up + '.' : 'This is the main concept.'],
                ['What to do', cs.check_task]
            ], qt: 'Concept check', q: `In your own words, what is ${concept.name.toLowerCase()} and what does it do in this ${where}?`,
            chk: ['Says what it is', 'Explains how it works', `Uses terms from the ${where}`]
        },
        {
            t: 'Phase 2: Understanding', intro: us.key_meaning, parts: [
                ...us.relationships.map(r => ['Linked to ' + r.element, `${r.relation}. ${r.explanation}`]),
                ...us.effects_inside.map(x => ['Inside the topic, in ' + x.system, x.effect]),
                ...us.effects_outside.map(x => ['Outside the topic, in ' + x.system, x.effect]),
                ['In depth', us.in_depth]
            ], qt: 'Understanding check', q: `Explain how ${concept.name.toLowerCase()} connects to ${first.toLowerCase()}, and what it does outside this ${where}.`,
            chk: ['Links it to another element', 'Describes an effect inside the topic', 'Describes an effect outside the topic']
        },
        {
            t: 'Phase 3: Implementation', intro: im.functioning_system, parts: [
                [`In this ${where}`, im.core_system_use],
                ...im.manipulations.map(m => ['In ' + m.system, `${m.manipulation} Result: ${m.result}`]),
                ['Parts of the working system', im.system_components.join('; ')],
                ['Its role', im.concept_role],
                ['Without it', im.consequence_of_absence]
            ], qt: 'Implementation check', q: `Describe a system where ${concept.name.toLowerCase()} could be changed or controlled, and say what you expect to happen.`,
            chk: ['Names a system', 'Says how the concept is manipulated', 'States the result']
        }
    ];
}

// How everything in a note or question fits together (the exploded view).
function mapView(map, title) {
    if (!map || !map.nodes || !map.nodes.length)
        return '';
    const kids = id => map.nodes.filter(n => n.parent === id);
    const name = id => (map.nodes.find(n => n.id === id) || {}).name || id;
    const draw = (n, depth) => `<div style='margin-left:${depth * 14}px'><div class='li' style='padding:6px 0'><div><b>${E(n.name)}</b><div class='sub'>${E(n.role_in_anchor || n.summary || '')}</div>${(n.relations || []).slice(0, 3).map(r => `<div class='sub'>↳ ${E(r.kind)} ${E(name(r.target))}</div>`).join('')}</div></div>${kids(n.id).map(k => draw(k, depth + 1)).join('')}</div>`;
    const root = map.nodes.find(n => n.id === map.anchor) || map.nodes[0];
    return `<div class='card'><b>${E(title || 'How it fits together')}</b>${map.lineage && map.lineage.length ? `<div class='sub'>${map.lineage.map(E).join(' › ')}</div>` : ''}<div style='margin-top:8px'>${draw(root, 0)}</div></div>`;
}

const roadmapCard = f => {
    const g = f.concepts.find(c => c.id === basicsConceptId);
    return `<div class='card'><b>${E(f.title)}</b><div class='sub'>${E(f.course_code || (f.kind === 'note' ? 'Lesson' : 'Test'))} · ${f.concepts.length} concepts</div><div style='margin-top:10px'>${f.concepts.map(c => {
        const on = g && c.id === g.id && !masteryOpen, done = c.phases_done || 0;
        return `<button class='rm${on ? ' on' : ''}' data-ci='${E(c.id)}'>${c.mastered ? '★ ' : done >= 3 ? '✓ ' : ''}${E(c.name)}</button>${on ? `<div class='sb'>${PHASE_NAMES.map((n, j) => `<button class='rs${j === phaseIndex ? ' on' : ''}' data-ph='${j}' ${j > done ? 'disabled' : ''}>${j < done ? '✓ ' : ''}${n}</button>`).join('')}</div>` : ''}`;
    }).join('')}<button class='rm${masteryOpen ? ' on' : ''}' data-mc ${flowAllDone(f) ? '' : 'disabled'}>Mastery check</button></div></div>`;
};

// ---------------------------------------------------------------- the list of Basics
const flowKicker = f => f.kind === 'note' ? 'LESSON BASICS' + (f.course_code ? ' · ' + f.course_code : '') : 'TEST BASICS' + (f.course_code ? ' · ' + f.course_code : '');

function flowRow(f, i) {
    const o = openBasicsRow === i, p = flowPercent(f), busy = f.status === 'processing', failed = f.status === 'failed';
    const right = busy ? `<b style='font-size:13px'>BUILDING…</b>` : failed ? `<b style='font-size:13px;color:#b3261e'>FAILED</b>` : `<span style='text-align:right'><span class='sub' style='font-size:11px'>PROGRESS</span><br><b style='color:var(--cr);font-size:13px'>${p}%</b></span><span style='width:110px'>${progressBar(p)}</span>`;
    const body = o ? (busy ? `<p class='sub' style='margin-top:12px'>Basics is reading this lesson. It opens here as soon as the concepts are mapped, usually within a minute or two.</p>` : failed ? `<p class='sub' style='margin-top:12px'>This Basics could not be built. Ask your instructor to generate it again.</p>` : `<div style='margin-top:12px'>${f.concepts.map(c => `<div class='li'><span>${c.mastered ? '★ ' : (c.phases_done || 0) >= 3 ? '✓ ' : ''}${E(c.name)}</span><span class='sub'>${c.mastered ? 'Mastered' : Math.min(c.phases_done || 0, 3) + ' of 3 phases'}</span></div>`).join('')}<button class='btn p' data-open-flow='${E(f.id)}'>${p ? 'Continue' : 'Start'} Basics</button></div>`) : '';
    return `<div class='card' style='padding:14px 18px'><button class='acc2' data-bx='${i}' aria-expanded='${o}' style='align-items:center;margin:0'><span style='display:flex;gap:14px;align-items:center'><span class='sqb'></span><span><span style='font-size:11px;color:var(--cr);font-weight:600'>${E(flowKicker(f))}</span><br><b style='text-transform:uppercase'>${E(f.title)}</b></span></span><span style='display:flex;gap:14px;align-items:center'>${right}<span>${o ? '⌃' : '⌄'}</span></span></button>${body}</div>`;
}

function basicsList() {
    const ready = FLOWS.filter(f => f.status === 'ready'), all = ready.flatMap(f => f.concepts), mastered = all.filter(c => c.mastered).length;
    const pct = all.length ? Math.round(mastered / all.length * 100) : 0;
    const empty = currentRole === 'rogue'
        ? `Add a note in <b>Threads</b>, or upload a test in <b>Upload scripts</b>. Your Basics will appear here.`
        : `Your Basics will appear here after you submit a test, or when your instructor publishes a lesson note.`;
    const notes = NOTES.filter(n => n.basics_status === 'ready').slice(0, 3);
    return heroHeader('Basics', 'all your Basics', 'Basics', 'Every test and lesson gets a Basics for the concepts to work on.', pct, 'CONCEPTS MASTERED', `${mastered} / ${all.length}`) + `<div class='stack' style='margin-top:18px'>${FLOWS.length ? FLOWS.map(flowRow).join('') : `<div class='card'><p class='sub' style='margin:0'>${empty}</p></div>`}</div><div class='two' style='margin-top:18px'><div class='card hero' style='padding:28px'><b style='font-size:18px'>Ready to prove it?</b><p class='sub'>Finish every concept in a Basics to unlock its mastery check. You will get a real scenario with the key idea taken out, and fix it.</p></div><div class='card'><b>Open a lesson</b>${notes.length ? `<div class='chips' style='margin-top:10px'>${notes.map(n => `<button data-th='${E(n.id)}'>${E(n.title)}</button>`).join('')}</div>` : `<p class='sub'>No lessons yet.</p>`}</div></div>`;
}

// ---------------------------------------------------------------- one Basics
function flowScreen() {
    const f = curFlow();
    if (!f)
        return `<button class='btn' data-v='basics'>‹ Back to Basics</button><div class='card' style='margin-top:12px'>That Basics is no longer available.</div>`;
    const back = f.kind === 'note' ? `<button class='btn' data-v='lecture'>‹ Back to lesson</button>` : `<button class='btn' data-v='basics'>‹ Back to Basics</button>`;
    const crumb = `<div class='crumb' style='margin-top:12px'>Basics › ${E(f.title)}</div>`;

    if (masteryOpen) {
        loadForMastery();
        const cards = f.concepts.map(c => {
            const p = UNITS[c.unit_id];
            if (!p)
                return `<div class='card'><b>${E(c.name)}</b><p class='sub'>Loading…</p></div>`;
            const m = p.unit.mastery, r = masteryResults[c.unit_id];
            return `<div class='card'><b>${E(c.name)}</b>${c.mastered ? ` <span class='b ok'>Mastered</span>` : ''}<p>${E(m.scenario)}</p><p><b>What happened:</b> ${E(m.observed_result)}</p><p>${E(m.question)}</p><textarea class='ans' data-ma='${E(c.unit_id)}' aria-label='Answer for ${E(c.name)}' placeholder='Say what is missing, fix the system, and prove how it fixes it.'></textarea><div class='row' style='justify-content:space-between;align-items:center;margin-top:8px'><span class='sub'>${p.progress.attempts ? `Best so far: ${Math.round((p.progress.best_score || 0) * 100)}% · ${p.progress.attempts} attempt${p.progress.attempts === 1 ? '' : 's'}` : 'Not attempted yet'}</span><button class='cta' data-grade='${E(c.unit_id)}'>Check my answer</button></div>${r ? gradeCard(r) : ''}</div>`;
        }).join('');
        return `${back}${crumb}<h1>Mastery check</h1>${basicsError ? `<div class='alert'>${E(basicsError)}</div>` : ''}<div class='two'><div class='stack'>${cards}</div><div class='stack'>${roadmapCard(f)}</div></div>`;
    }

    const c = curConcept();
    if (!c)
        return `${back}<div class='card' style='margin-top:12px'>Choose a concept.</div>`;
    const entry = UNITS[c.unit_id];
    if (!entry) {
        loadCurrent();
        return `${back}${crumb}<div class='row' style='justify-content:space-between;align-items:center'><h1 style='margin:6px 0 0'>${E(c.name)}</h1></div><div class='two' style='margin-top:16px'><div class='stack'><div class='card'>${basicsError ? `<p>${E(basicsError)}</p><button class='btn' data-retry-unit>Try again</button>` : `<p class='sub' style='margin:0'><b>Building this concept…</b><br>The AI is writing the explanation. This can take a little while the first time.</p>`}</div></div><div class='stack'>${roadmapCard(f)}</div></div>`;
    }

    const u = entry.unit, ph = phaseContent(f, c, u)[phaseIndex];
    const kids = u.kids.map(k => f.concepts.find(x => x.id === k.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''))).filter(Boolean);
    const exploded = f.kind === 'test' ? (f.exploded || []).map(x => mapView(x.map, 'How question ' + x.number + ' fits together')).join('') : '';
    return `${back}${crumb}<div class='row' style='justify-content:space-between;align-items:center'><div><span class='b'>${E(flowKicker(f))}</span> <span class='sub'>Concept ${f.concepts.indexOf(c) + 1} of ${f.concepts.length}</span><h1 style='margin:6px 0 0'>${E(c.name)}</h1></div></div>
<div class='two' style='margin-top:16px'><div class='stack'><div class='card'><h2 style='margin:0 0 8px'>${ph.t}</h2><p>${E(ph.intro)}</p>${ph.parts.filter(p => p[1]).map((p, i) => `<p><span class='num'>${String(i + 1).padStart(2, '0')}</span><b>${E(p[0])}:</b> ${E(p[1])}</p>`).join('')}<h2 style='margin:18px 0 6px;font-size:18px'>${ph.qt}</h2><p>${E(ph.q)}</p></div>
<div class='card'><b>Write your answer here</b><textarea class='ans' style='min-height:130px' aria-label='Your answer' placeholder='Start typing your answer'></textarea><div class='row' style='justify-content:space-between;align-items:center;margin-top:14px'><span class='sub'>This check is for your own practice. The mastery check is graded.</span><button class='cta' data-done>${phaseIndex < 2 ? 'Complete phase' : 'Complete concept'}</button></div></div></div>
<div class='stack'>${roadmapCard(f)}<div class='card'><b>This phase checks</b>${ph.chk.map(x => `<div class='li'>${E(x)}</div>`).join('')}</div>${f.kind === 'test' ? `<div class='card hero'><b>Where it went wrong</b><p class='sub'>${E(u.ctx)}</p></div>` : ''}<div class='card'><b>Basics Thread</b><p class='sub'>${u.up ? 'Part of: ' + E(u.up) : 'This is the main concept.'}</p>${kids.length ? `<div class='chips' style='margin-top:8px'>${kids.map(k => `<button data-ci='${E(k.id)}'>${E(k.name)}</button>`).join('')}</div>` : `<p class='sub'>No deeper parts in this ${f.kind === 'note' ? 'note' : 'test'}.</p>`}</div>${exploded}</div></div>`;
}

function gradeCard(r) {
    const g = r.grade;
    return `<div class='card' style='margin-top:12px;background:var(--tint)'><div class='row' style='justify-content:space-between;align-items:center'><b>${g.mastered ? 'Mastered' : 'Not mastered yet'}</b><span class='b${g.mastered ? ' ok' : ''}'>${Math.round(g.score * 100)}%</span></div><p>${E(g.feedback)}</p>${g.criteria.map(c => `<div class='li'><div><b>${c.met ? '✓' : '✗'} ${E(c.criterion)}</b>${c.comment ? `<div class='sub'>${E(c.comment)}</div>` : ''}</div></div>`).join('')}${g.misconceptions && g.misconceptions.length ? `<p class='sub'><b>Watch out for:</b> ${g.misconceptions.map(E).join('; ')}</p>` : ''}</div>`;
}

pages.basics = () => {
    if (inBasicsFlow)
        return flowScreen();
    return basicsList();
};
pages.dx = pages.basics;

// ---------------------------------------------------------------- opening a Basics
function startFlow(flowId, conceptId) {
    const f = FLOWS.find(x => x.id === flowId);
    if (!f)
        return;
    basicsFlowId = flowId;
    masteryOpen = false;
    basicsError = '';
    const first = f.concepts.find(c => (c.phases_done || 0) < 3) || f.concepts[0];
    const c = f.concepts.find(x => x.id === conceptId) || first;
    basicsConceptId = c ? c.id : null;
    phaseIndex = c ? Math.min(c.phases_done || 0, 2) : 0;
    if (f.kind === 'note' && c)
        basicsTrail[f.id] = basicsTrail[f.id] && basicsTrail[f.id].length ? basicsTrail[f.id] : [];
    inBasicsFlow = true;
    showPage('basics', 1);
}

// Called from the lecture page: open this lesson's Basics at a concept.
function openLessonBasics(noteId, conceptId) {
    const f = FLOWS.find(x => x.id === 'note:' + noteId);
    if (!f) {
        toast('This lesson has no Basics yet');
        return;
    }
    startFlow(f.id, conceptId);
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-bx]')) {
        openBasicsRow = openBasicsRow === +x.dataset.bx ? -1 : +x.dataset.bx;
        redrawBasics();
        return;
    }
    if (x = t.closest('[data-open-flow]')) {
        startFlow(x.dataset.openFlow);
        return;
    }
    if (x = t.closest('[data-th]')) {
        showPage('lecture');
        openNote(x.dataset.th);
        return;
    }
    if (currentPage !== 'basics' || !inBasicsFlow)
        return;
    const f = curFlow();
    if (!f)
        return;
    if ((x = t.closest('[data-ph]')) && !x.disabled) {
        phaseIndex = +x.dataset.ph;
        redrawBasics();
        window.scrollTo(0, 0);
        return;
    }
    if (x = t.closest('[data-ci]')) {
        const c = f.concepts.find(k => k.id === x.dataset.ci);
        if (c) {
            basicsConceptId = c.id;
            phaseIndex = Math.min(c.phases_done || 0, 2);
            masteryOpen = false;
            basicsError = '';
            if (f.kind === 'note') {
                const tr = basicsTrail[f.id] = basicsTrail[f.id] || [];
                if (tr[tr.length - 1] !== c.name)
                    tr.push(c.name);
            }
            redrawBasics();
            window.scrollTo(0, 0);
        }
        return;
    }
    if (t.closest('[data-retry-unit]')) {
        basicsError = '';
        redrawBasics();
        return;
    }
    if (t.closest('[data-mc]')) {
        masteryOpen = true;
        basicsError = '';
        redrawBasics();
        window.scrollTo(0, 0);
        return;
    }
    if (t.closest('[data-done]')) {
        const c = curConcept(), btn = t.closest('[data-done]');
        if (!c || !c.unit_id)
            return;
        btn.disabled = true;
        const progress = await attempt(() => api.post(`/api/basics/units/${c.unit_id}/phase`, { phase: phaseIndex + 1 }));
        btn.disabled = false;
        if (!progress)
            return;
        c.phases_done = progress.phases_done;
        if (UNITS[c.unit_id])
            UNITS[c.unit_id].progress = progress;
        if (phaseIndex < 2) {
            phaseIndex++;
        }
        else {
            const next = f.concepts.find(k => (k.phases_done || 0) < 3);
            if (!next) {
                masteryOpen = true;
            }
            else {
                basicsConceptId = next.id;
                phaseIndex = Math.min(next.phases_done || 0, 2);
            }
        }
        redrawBasics();
        window.scrollTo(0, 0);
        return;
    }
    if (x = t.closest('[data-grade]')) {
        const id = x.dataset.grade, box = document.querySelector(`[data-ma='${id}']`), answer = box ? box.value.trim() : '';
        if (!answer) {
            toast('Write your answer first');
            return;
        }
        x.disabled = true;
        x.textContent = 'Checking…';
        const r = await attempt(() => api.post(`/api/basics/units/${id}/mastery`, { answer }));
        if (!r) {
            x.disabled = false;
            x.textContent = 'Check my answer';
            return;
        }
        masteryResults[id] = r;
        const c = f.concepts.find(k => k.unit_id === id);
        if (c) {
            c.mastered = r.progress.mastered;
            c.best_score = r.progress.best_score;
        }
        if (UNITS[id])
            UNITS[id].progress = r.progress;
        // Keep what the learner typed in the other boxes while the page redraws.
        const typed = {};
        document.querySelectorAll('[data-ma]').forEach(a => { typed[a.dataset.ma] = a.value; });
        redrawBasics();
        document.querySelectorAll('[data-ma]').forEach(a => { a.value = typed[a.dataset.ma] || ''; });
    }
});
