// ======================================================================
// test-list.js
// Instructor Assignments page: list of tests with filters and actions.
// ======================================================================

const filteredTests = () => TESTS.filter(r => (testFilters.c === 'All' || r[1] === testFilters.c) && (testFilters.t === 'All' || r[2] === testFilters.t) && (testFilters.s === 'All' || r[3] === testFilters.s) && r[0].toLowerCase().includes(testFilters.q.toLowerCase()));

const testRows = () => {
    const r = filteredTests();
    return r.length ? r.map(x => `<div class='li'><div><b>${E(x[0])}</b><div class='sub'>${x[11] ? '' : `<span class='sp'>${E(x[10] || 'Earlier term')}</span> `}${E(x[2])} · ${plural(x[5], 'question')} · ${x[6]} marks · ${x[4] ? 'Due ' + E(x[4]) : 'No due date'}</div></div><span class='b${x[3] === 'Published' ? ' ok' : ''}'>${E(x[3])}</span><span class='sub'>${x[7]}/${x[8]} submitted</span><span style='display:flex;gap:6px;flex-wrap:wrap'>${x[3] === 'Draft' ? `<button class='btn' data-tstat='${E(x[9])}:Published'>Publish</button>` : `<button class='btn' data-as='${E(x[9])}'>Submissions</button> <button class='btn' data-ups='${E(x[9])}'>Upload scripts</button> <button class='btn' data-tstat='${E(x[9])}:${x[3] === 'Closed' ? 'Published' : 'Closed'}'>${x[3] === 'Closed' ? 'Reopen' : 'Close'}</button>`}<button class='btn' data-te='${E(x[9])}'>${x[3] === 'Draft' ? 'Continue editing' : 'Edit'}</button></span></div>`).join('') : (TESTS.length ? `<p class='sub'>Nothing matches these filters. Clear a filter to see everything.</p>` : `<div class='tl-empty'><b>No assignments yet</b><p class='sub'>Set an assignment, test or quiz for a course. Students see it once you publish it, and their answers are marked against your criteria.</p><button class='btn p' data-tnew>${icon('plus', 16)} New assignment</button></div>`);
};

pages.tlist = () => pageHeader('Assignments', 'Assignments, tests and quizzes you have set.', `<button class='btn p' data-tnew>${icon('plus', 16)} New assignment</button>`) + `<div class='grid' style='margin-bottom:16px'>${statCard('Published', TESTS.filter(r => r[3] === 'Published').length)}${statCard('Drafts', TESTS.filter(r => r[3] === 'Draft').length)}${statCard('Awaiting grading', SUBMISSIONS.filter(r => r[4] === 'Ungraded').length)}</div><div class='card'><div class='row'>${filterSearch('t', 'q', 'Search by title')}${filterSelect('Course', 't', 'c', COURSE_FILTER_OPTIONS())}${filterSelect('Type', 't', 't', ['All', 'Assignment', 'Test', 'Quiz'])}${filterSelect('Status', 't', 's', ['All', 'Published', 'Draft', 'Closed'])}</div><div id='tl'>${testRows()}</div></div>`;

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-tnew]')) {
        newBuilder();
        showPage('tcreate');
        return;
    }
    if (x = t.closest('[data-te]')) {
        openBuilder(x.dataset.te);
        return;
    }
    if (x = t.closest('[data-tstat]')) {
        const [id, status] = x.dataset.tstat.split(':');
        if (await attempt(() => api.post(`/api/tests/${id}/status`, { status }), { success: status === 'Published' ? 'Published' : 'Closed' }))
            await refreshData();
        return;
    }
    // "Submissions" button on a test: open the submissions list filtered to that test.
    if (x = t.closest('[data-as]')) {
        clearSubmissionFilters();
        const test = TEST_DATA[x.dataset.as];
        submissionFilters.a = test ? test.title : 'All';
        showPage('sublist');
    }
});
