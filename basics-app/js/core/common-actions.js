// ======================================================================
// common-actions.js
// Behaviour shared by every page: vibration on tap, [data-toast] buttons, and the "(sample)" message for buttons that are not wired up yet.
// ======================================================================

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    const b = t.closest('button');
    if (b && !b.disabled)
        vibrate(b.classList.contains('cta') || b.classList.contains('p') ? [12, 40, 12] : 8);
    if (x = t.closest('[data-toast]'))
        toast(x.dataset.toast);
    if (b && !b.disabled && !Object.keys(b.dataset).length && !b.id && !b.closest('#land, form')) {
        if (b.closest('.chips'))
            b.classList.toggle('on2');
        else
            toast((b.textContent.trim() || 'Action') + ': done (sample)');
    }
});


// Fill a note editor from a file. PDFs are read on the server (text PDFs only);
// .txt and .md are read in the browser.
async function importNoteFile(file, bodySel, titleSel) {
    const isPdf = /\.pdf$/i.test(file.name) || file.type === 'application/pdf';
    if (file.size > 10 * 1024 * 1024) {
        toast('That file is too large (10 MB at most)');
        return;
    }
    let text = '', title = file.name.replace(/\.[^.]+$/, '');
    if (isPdf) {
        toast('Reading the PDF…');
        const form = new FormData();
        form.append('file', file, file.name);
        const r = await attempt(() => api.upload('/api/notes/extract', form));
        if (!r)
            return;
        text = r.text;
        if (r.truncated)
            toast('The PDF was long, so only the first part was loaded. Split it into lessons.');
    }
    else {
        text = await file.text();
    }
    $(bodySel).value = text.slice(0, 60000);
    if (titleSel && $(titleSel) && !$(titleSel).value)
        $(titleSel).value = title.slice(0, 120);
    if (isPdf && text)
        toast('PDF loaded. Check the text, then continue.');
}
