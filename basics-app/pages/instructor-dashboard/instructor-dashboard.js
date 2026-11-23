// ======================================================================
// instructor-dashboard.js
// Instructor dashboard, built from the instructor's own courses, students
// and submissions.
// ======================================================================

const todayIndex = () => (new Date().getDay() + 6) % 7;

pages.inst = () => {
    const S = STATS, weekly = S.weekly || [0, 0, 0, 0, 0, 0, 0], active = weekly.filter(Boolean), avg = active.length ? Math.round(active.reduce((a, b) => a + b, 0) / active.length) : 0;
    const waiting = SUBMISSIONS.filter(r => r[4] === 'Ungraded'), failed = SUBMISSIONS.filter(r => r[4] === 'failed');
    const soon = Object.values(TEST_DATA).filter(t => t.status === 'Published' && t.due_at && dayDiff(t.due_at) >= -7 && dayDiff(t.due_at) <= 0).slice(0, 3);
    const recent = SUBMISSIONS.slice(0, 3), dist = S.distribution || [];
    return `<div class='row' style='justify-content:space-between;align-items:center'><div><h1 style='margin:0'>Welcome back, ${E(ME.name)}</h1><p class='sub' style='margin:4px 0 0'>${E(SCHOOL ? SCHOOL.name : '')}</p></div><span class='b'>Waiting for you: ${S.pending || 0}</span></div>
<div class='two' style='margin-top:16px'><div class='stack'>
<div class='grid'>${statCard('Total students', S.students || 0)}${statCard('Pending submissions', S.pending || 0)}${statCard('At-risk students', S.at_risk || 0)}${statCard('Overdue submissions', S.overdue || 0)}</div>
<div class='row'><div class='card' style='flex:1 1 280px'><b>Weekly accuracy trend</b>${barChart(weekly, WEEK_DAYS, todayIndex())}</div><div class='card' style='flex:1 1 240px'><b>Student distribution</b><div style='text-align:center'>${donutChart(S.students || 0, 0.6)}</div><div class='sub'>${dist.map(d => E(d[0]) + ' (' + d[1] + ')').join(' · ') || 'No courses yet'}</div></div></div>
<div class='row'><div class='card' style='flex:1 1 260px'><b>Performance analysis</b><div class='row' style='margin:10px 0'><div><div class='sub'>Average this week</div><b>${active.length ? avg + '%' : 'No graded work yet'}</b></div></div><b>Missed concepts</b>${(S.missed_concepts || []).map(c => `<div style='margin-top:10px'>${E(c[0])} <span class='sub'>${c[1]} time${c[1] === 1 ? '' : 's'}</span><div class='mb'><i style='width:${Math.min(100, c[1] * 15)}%'></i></div></div>`).join('') || `<p class='sub'>No missed concepts yet.</p>`}</div>
<div class='card' style='flex:1 1 260px'><div class='row' style='justify-content:space-between'><b>Alerts and warnings</b>${S.overdue || failed.length ? `<span class='b'>Critical</span>` : ''}</div>${S.overdue ? `<div class='alert'><span><b>${S.overdue} ungraded submission${S.overdue === 1 ? '' : 's'}</b><br><span class='sub'>Older than 3 days</span></span><button class='btn' data-v='sublist'>Grade now</button></div>` : ''}${S.at_risk ? `<div class='alert'><span><b>${S.at_risk} at-risk student${S.at_risk === 1 ? '' : 's'}</b><br><span class='sub'>Accuracy below 65% or falling</span></span><button class='btn' data-v='prog'>View</button></div>` : ''}${failed.length ? `<div class='alert'><span><b>${failed.length} script${failed.length === 1 ? '' : 's'} could not be processed</b><br><span class='sub'>Open it and use Retry</span></span><button class='btn' data-v='sublist'>Review</button></div>` : ''}${!S.overdue && !S.at_risk && !failed.length ? `<p class='sub'>Nothing needs your attention.</p>` : ''}</div></div>
<div class='row'><div class='card' style='flex:1 1 280px'><b>Needs grading</b>${waiting.slice(0, 3).map(s => `<div class='li'><div><b>${E(s[0])}</b><div class='sub'>${E(s[2])}</div></div><button class='btn p' data-rv='${E(s[8])}'>Grade</button></div>`).join('') || `<p class='sub'>You are all caught up.</p>`}<button class='btn' style='width:100%;margin-top:8px' data-v='sublist'>View all submissions</button></div>
<div class='card' style='flex:1 1 280px'><b>Communication</b><input class='ci' id='an-title' placeholder='Title' aria-label='Announcement title' maxlength='120' style='width:100%;margin-top:8px'><textarea class='ans' id='an-body' aria-label='Announcement' placeholder='Write an announcement for all your classes'></textarea><div class='row' style='margin-top:10px;justify-content:flex-end'><button class='btn p' data-qpost>Post</button></div></div></div>
</div><div class='stack'>
<div class='card'><b>Calendar</b><div class='sub'>${monthLabel()}</div>${calendarGrid()}</div>
<div class='card'><b>Upcoming deadlines</b>${soon.map(t => `<div class='li'><div><b>${E(t.title)}</b><div class='sub'>Due ${E(fmtDay(t.due_at))} · ${t.submitted}/${t.enrolled} submitted</div></div></div>`).join('') || `<p class='sub'>No deadlines this week.</p>`}</div>
<div class='card'><b>Recent activity</b>${recent.map(s => `<div class='li'><span>${E(s[0])} submitted ${E(s[2])}</span><span class='sub'>${E(s[3])}</span></div>`).join('') || `<p class='sub'>No submissions yet.</p>`}</div>
</div></div>`;
};

document.addEventListener('click', async e => {
    if (!e.target.closest('[data-qpost]'))
        return;
    const title = $('#an-title').value.trim(), body = $('#an-body').value.trim();
    if (!title || !body) {
        toast('Add a title and a message');
        return;
    }
    const r = await attempt(() => api.post('/api/announcements', { course_ids: [], title, body }));
    if (r) {
        toast(`Sent to ${r.sent_to} student${r.sent_to === 1 ? '' : 's'}`);
        await refreshData();
    }
});
