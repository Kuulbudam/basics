// ======================================================================
// upload-scripts.js
// Instructor "Upload scripts": photos of paper-test answers for one student
// or in bulk. Each page is one question, in order. The server reads the
// handwriting, finds the first wrong step in each answer and builds the
// student's Basics.
// ======================================================================

const uploadForm = { m: 'one', a: '', s: '', f: [], b: [], done: '', busy: false }, uploadedScripts = [];

const matricKeyFromFilename = s => s.replace(/\.[^.]+$/, '').split(/[_\s]/)[0].replace(/-/g, '/').toUpperCase();
const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const SCRIPT_TYPES = [...IMAGE_TYPES, 'application/pdf'];
const isScriptFile = f => SCRIPT_TYPES.includes(f.type) || /\.pdf$/i.test(f.name);

// Tests that have at least one written question can take a paper script.
const uploadableTests = () => Object.values(TEST_DATA).filter(t => t.status !== 'Draft' && t.questions.some(q => q.t !== 'Multiple choice'));
const uploadableStudents = () => {
    const t = TEST_DATA[uploadForm.a], l = USERS.filter(u => u.s === 'Active' && (!t || coursesOfStudent(u).includes(t.course_code)));
    return t ? l : USERS.filter(u => u.s === 'Active');
};

const pageThumb = f => f.img ? `<img src='${f.url}' alt='' style='width:56px;height:56px;object-fit:cover;border-radius:8px'>` : `<span class='sqb' style='width:56px;height:56px;display:flex;align-items:center;justify-content:center;color:#fff'>${icon('file', 22)}</span>`;

const pageRows = f => f.map((x, i) => `<div class='li'><span style='display:flex;gap:12px;align-items:center'>${pageThumb(x)}<span><b>Page ${i + 1}${TEST_DATA[uploadForm.a] ? ' · question ' + (i + 1) : ''}</b><div class='sub'>${E(x.name)}</div></span></span><button class='btn' data-ur='${i}' aria-label='Remove page ${i + 1}'>${icon('trash', 16)}</button></div>`).join('');

const singleUploadCard = S => `<div class='card'><label class='fl'>Student<select class='ci' data-u='s'><option value=''>Select a student</option>${S.map(u => `<option value='${E(u.id)}'${uploadForm.s === u.id ? ' selected' : ''}>${E(u.n)} (${E(u.m)})</option>`).join('')}</select></label><p class='sub'>Add every page of the script, in order. One page per question. JPEG, PNG or WebP photos work.</p><input type='file' id='upf' accept='image/jpeg,image/png,image/webp,application/pdf,.pdf' multiple aria-label='Script pages'>${pageRows(uploadForm.f)}<div style='margin-top:12px'><button class='cta' data-uu ${uploadForm.a && uploadForm.s && uploadForm.f.length && !uploadForm.busy ? '' : 'disabled'}>${uploadForm.busy ? 'Uploading…' : 'Upload script'}</button></div></div>`;

const bulkUploadCard = S => `<div class='card'><p class='sub'>Select all the scripts at once. Name each file with the student matric number, using dashes instead of slashes, such as VUG-CEG-26-3300.jpg. Extra pages can be named VUG-CEG-26-3300_2.jpg.</p><input type='file' id='upb' accept='image/jpeg,image/png,image/webp,application/pdf,.pdf' multiple aria-label='Script files'>${uploadForm.b.length ? table(['Matric no.', 'Pages', 'Student'], uploadForm.b.map((g, i) => [E(g.k), g.f.length, `<select class='ci' data-bs='${i}' aria-label='Student for ${E(g.k)}'><option value=''>Not matched</option>${S.map(u => `<option value='${E(u.id)}'${g.s === u.id ? ' selected' : ''}>${E(u.n)}</option>`).join('')}</select>`])) + `<p class='sub'>${uploadForm.b.filter(g => g.s).length} of ${uploadForm.b.length} scripts matched. Unmatched scripts are skipped.</p>` : ''}<div style='margin-top:12px'><button class='cta' data-ub ${uploadForm.a && uploadForm.b.some(g => g.s) && !uploadForm.busy ? '' : 'disabled'}>${uploadForm.busy ? 'Uploading…' : 'Upload ' + (uploadForm.b.filter(g => g.s).length || '') + ' scripts'}</button></div></div>`;

pages.upl = () => {
    const T = uploadableTests(), S = uploadableStudents(), one = uploadForm.m === 'one';
    return pageHeader('Upload scripts', 'Upload student scripts for paper tests on their behalf. They are transcribed and diagnosed like any other submission.') + (uploadForm.done ? `<div class='alert' style='margin:0 0 14px'><span><b>${E(uploadForm.done)}</b><br><span class='sub'>Transcription and diagnosis are running. Students were notified.</span></span><button class='btn' data-v='sublist'>View submissions</button></div>` : '') + `<div class='two'><div class='stack'><div class='card'><label class='fl'>Test<select class='ci' data-u='a'><option value=''>Select a test</option>${T.map(t => `<option value='${E(t.id)}'${uploadForm.a === t.id ? ' selected' : ''}>${E(t.title)}</option>`).join('')}</select></label><div class='chips'><button class='${one ? 'on2' : ''}' data-um2='one'>One student</button><button class='${one ? '' : 'on2'}' data-um2='bulk'>Bulk upload</button></div></div>${one ? singleUploadCard(S) : bulkUploadCard(S)}</div><div class='stack'><div class='card'><b>How it works</b><div class='li'><span><b>1.</b> Choose the test.</span></div><div class='li'><span><b>2.</b> Add the script pages for one student, or many scripts at once.</span></div><div class='li'><span><b>3.</b> Basics reads the handwriting and finds the first wrong step in each answer.</span></div><div class='li'><span><b>4.</b> Check the transcription, then mark.</span></div></div><div class='card'><b>Uploaded this session</b>${uploadedScripts.length ? uploadedScripts.map(u => listRow(E(u[0]), `${E(u[1])} · ${u[2]} pages`, 'Uploaded', '')).join('') : `<p class='sub'>Nothing yet.</p>`}</div></div></div>`;
};

async function sendScript(student, files) {
    const form = new FormData();
    form.append('test_id', uploadForm.a);
    form.append('student_id', student.id);
    files.forEach(f => form.append('files', f.file, f.name));
    return attempt(() => api.upload('/api/submissions/upload', form));
}

async function finishUpload(count) {
    const t = TEST_DATA[uploadForm.a];
    uploadForm.done = `${count} script${count > 1 ? 's' : ''} uploaded for ${t ? t.title : 'the test'}`;
    uploadForm.busy = false;
    await refreshData({ draw: false });
    toast(uploadForm.done);
    rerenderPage('upl', 'upl');
}

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (currentPage !== 'upl')
        return;
    if (d.u && t.tagName === 'SELECT') {
        uploadForm[d.u] = t.value;
        if (d.u === 'a')
            uploadForm.s = '';
        uploadForm.done = '';
        rerenderPage('upl', 'upl');
    }
    if (d.bs !== undefined) {
        uploadForm.b[+d.bs].s = t.value;
        rerenderPage('upl', 'upl');
    }
    if (t.id === 'upf' && t.files.length) {
        [...t.files].forEach(f => {
            if (!isScriptFile(f)) {
                toast(f.name + ' is not a PDF or a JPEG, PNG or WebP photo');
                return;
            }
            const img = IMAGE_TYPES.includes(f.type);
            uploadForm.f.push({ name: f.name, file: f, url: img ? URL.createObjectURL(f) : '', img });
        });
        rerenderPage('upl', 'upl');
    }
    if (t.id === 'upb' && t.files.length) {
        const S = uploadableStudents(), g = {};
        [...t.files].forEach(f => {
            if (!isScriptFile(f)) {
                toast(f.name + ' is not a PDF or a JPEG, PNG or WebP photo');
                return;
            }
            const k = matricKeyFromFilename(f.name);
            (g[k] = g[k] || []).push({ name: f.name, file: f });
        });
        uploadForm.b = Object.entries(g).map(([k, f]) => ({
            k, f: f.sort((a, b) => a.name.localeCompare(b.name)), s: (S.find(u => (u.m || '').toUpperCase() === k) || {}).id || ''
        }));
        rerenderPage('upl', 'upl');
    }
});

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (x = t.closest('[data-ups]')) {
        uploadForm.a = x.dataset.ups;
        uploadForm.s = '';
        uploadForm.done = '';
        showPage('upl');
        return;
    }
    if (currentPage !== 'upl')
        return;
    if (x = t.closest('[data-um2]')) {
        uploadForm.m = x.dataset.um2;
        uploadForm.done = '';
        rerenderPage('upl', 'upl');
    }
    if (x = t.closest('[data-ur]')) {
        const f = uploadForm.f.splice(+x.dataset.ur, 1)[0];
        URL.revokeObjectURL(f.url);
        rerenderPage('upl', 'upl');
    }
    if (t.closest('[data-uu]')) {
        const u = USERS.find(u => u.id === uploadForm.s);
        if (!u)
            return;
        uploadForm.busy = true;
        rerenderPage('upl', 'upl');
        const sub = await sendScript(u, uploadForm.f);
        if (sub) {
            uploadedScripts.unshift([shortName(u.n), (TEST_DATA[uploadForm.a] || {}).title || '', uploadForm.f.length]);
            uploadForm.f = [];
            uploadForm.s = '';
            await finishUpload(1);
        }
        else {
            uploadForm.busy = false;
            rerenderPage('upl', 'upl');
        }
    }
    if (t.closest('[data-ub]')) {
        const matched = uploadForm.b.filter(g => g.s);
        uploadForm.busy = true;
        rerenderPage('upl', 'upl');
        let ok = 0;
        for (const g of matched) {
            const u = USERS.find(y => y.id === g.s);
            if (u && await sendScript(u, g.f)) {
                ok++;
                uploadedScripts.unshift([shortName(u.n), (TEST_DATA[uploadForm.a] || {}).title || '', g.f.length]);
            }
        }
        uploadForm.b = [];
        if (ok)
            await finishUpload(ok);
        else {
            uploadForm.busy = false;
            rerenderPage('upl', 'upl');
        }
    }
});
