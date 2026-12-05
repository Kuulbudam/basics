// ======================================================================
// my-scripts.js
// Rogue learner "Upload scripts": photos or a PDF of a test they wrote, with
// an optional question paper or marking guide. The server transcribes each
// page, finds the first wrong step in every answer and builds a test Basics.
// Server: POST /api/learner/scripts (multipart), retry and delete.
// ======================================================================

let learnerScriptCourse = '';

const filesLine = (input, noun) => {
    const f = input && input.files ? [...input.files] : [];
    return f.length ? `${f.length} ${noun}${f.length === 1 ? '' : 's'} added: ${f.map(x => E(x.name)).join(', ')}` : '';
};

pages.lscripts = () => pageHeader('Upload scripts', 'Upload a test you wrote. Basics reads it, finds the first wrong step in each answer and builds a Basics for every concept you missed.')
    + `<div class='two'><div class='stack'><div class='card'><b>New test script</b><div class='row' style='margin-top:12px'>${learnerCourseSelect('ls-course', learnerScriptCourse)}<label class='fl' style='flex:2 1 240px'>Test name<input id='ls-title' maxlength='160' placeholder='e.g. Mid-semester test'></label></div>
<p class='sub' style='margin:0 0 6px'>Script pages, in order. Photos or a scanned PDF (${20} pages at most).</p><input type='file' id='ls-pages' accept='image/jpeg,image/png,image/webp,.pdf,application/pdf' multiple aria-label='Script pages'><div id='ls-pages-line' class='sub' style='margin-top:6px'></div>
<p class='sub' style='margin:16px 0 6px'>Question paper or marking guide (optional). Helps Basics check your answers.</p><input type='file' id='ls-guide' accept='image/jpeg,image/png,image/webp,.pdf,application/pdf' multiple aria-label='Question paper or marking guide'><div id='ls-guide-line' class='sub' style='margin-top:6px'></div>
<div class='row' style='justify-content:space-between;align-items:center;margin-top:16px'><label class='sub' style='display:flex;gap:8px;align-items:center'><input type='checkbox' id='ls-own'> This is my own work</label><button class='cta' data-ls-upload>${icon('upload', 16)} Upload and get Basics</button></div></div>
<div class='card'><div class='row' style='justify-content:space-between;align-items:center'><b>Your scripts</b><span class='sub'>${LEARNER_SCRIPTS.length}</span></div>${LEARNER_SCRIPTS.length ? LEARNER_SCRIPTS.map(scriptRow).join('') : `<p class='sub'>Nothing uploaded yet.</p>`}</div></div>
<div class='stack'><div class='card'><b>How it works</b><div class='li'><span><b>1.</b> Choose the course and add every page of the test.</span></div><div class='li'><span><b>2.</b> Basics transcribes your handwriting so you can check it.</span></div><div class='li'><span><b>3.</b> It finds the first wrong step in each answer and the concept behind it.</span></div><div class='li'><span><b>4.</b> Work through a Basics for each missed concept, then prove it with a mastery check.</span></div></div><div class='card hero'><b>Correct answers count too</b><p class='sub'>Even when you got it right, Basics checks that the understanding is there.</p></div></div></div>`;

document.addEventListener('change', e => {
    const t = e.target;
    if (currentPage !== 'lscripts')
        return;
    if (t.id === 'ls-pages')
        $('#ls-pages-line').innerHTML = filesLine(t, 'page');
    if (t.id === 'ls-guide')
        $('#ls-guide-line').innerHTML = filesLine(t, 'guide page');
    if (t.id === 'ls-course')
        learnerScriptCourse = t.value;
});

document.addEventListener('click', async e => {
    const btn = e.target.closest('[data-ls-upload]');
    if (!btn || currentPage !== 'lscripts')
        return;
    const title = $('#ls-title').value.trim(), pagesIn = $('#ls-pages').files, guideIn = $('#ls-guide').files;
    if (!title) {
        toast('Name the test');
        return;
    }
    if (!pagesIn.length) {
        toast('Add the pages of your script');
        return;
    }
    if (!$('#ls-own').checked) {
        toast('Confirm this is your own work');
        return;
    }
    const form = new FormData();
    form.append('title', title);
    form.append('course_id', $('#ls-course').value || '');
    form.append('own_work', 'true');
    [...pagesIn].forEach(f => form.append('files', f, f.name));
    [...guideIn].forEach(f => form.append('guide', f, f.name));
    btn.disabled = true;
    const r = await attempt(() => api.upload('/api/learner/scripts', form), { success: 'Script uploaded. Basics is reading it.' });
    btn.disabled = false;
    if (r) {
        learnerScriptCourse = '';
        await refreshData();
    }
});
