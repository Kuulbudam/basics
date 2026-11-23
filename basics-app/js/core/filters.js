// ======================================================================
// filters.js
// Search and filter bars used by the Assignments list and the Submissions list.
// ======================================================================

const testFilters = {
    q: '', c: 'All', t: 'All', s: 'All'
}, submissionFilters = {
    q: '', c: 'All', a: 'All', s: 'All', i: 'All', d: 'Any', o: 'Newest'
}, FILTERS = { t: testFilters, s: submissionFilters };

// The course choices come from the signed-in person's own courses.
const COURSE_FILTER_OPTIONS = () => ['All', ...SCHOOL_COURSES.map(c => c.c)];

const filterSelect = (l, fs, k, o) => `<label class='fl'>${l}<select class='ci' data-fs='${fs}' data-f='${k}'>${o.map(x => `<option${FILTERS[fs][k] === x ? ' selected' : ''}>${E(x)}</option>`).join('')}</select></label>`;

const filterSearch = (fs, k, p) => `<label class='fl'>Search<input data-fs='${fs}' data-f='${k}' value='${escapeHtml(FILTERS[fs][k])}' placeholder='${p}'></label>`;

const refreshFilteredList = k => {
    $(k === 't' ? '#tl' : '#sl').innerHTML = k === 't' ? testRows() : submissionRows();
};

document.addEventListener('input', e => {
    const t = e.target, d = t.dataset;
    if (d.fs && t.tagName === 'INPUT') {
        FILTERS[d.fs][d.f] = t.value;
        refreshFilteredList(d.fs);
    }
});

document.addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (d.fs && t.tagName === 'SELECT') {
        FILTERS[d.fs][d.f] = t.value;
        refreshFilteredList(d.fs);
    }
});
