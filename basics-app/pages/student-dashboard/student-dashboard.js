// ======================================================================
// student-dashboard.js
// Student / rogue learner dashboard (Overview), built from the learner's
// own progress.
// ======================================================================

let courseCardIndex = 0;

const firstName = () => String((ME && ME.name) || '').split(' ')[0] || 'there';

const courseCard = () => {
    if (!COURSES.length)
        return `<div class='card hero' id='cc'><b>No courses yet</b><p class='sub'>Join a course with the code from your instructor.</p><button class='btn' data-v='courses'>Join a course</button></div>`;
    courseCardIndex = Math.min(courseCardIndex, COURSES.length - 1);
    const c = COURSES[courseCardIndex];
    return `<div class='card hero' id='cc'><div class='row' style='justify-content:space-between;align-items:center'><span class='b'>${courseCardIndex ? 'Enrolled course' : 'Active course'}</span><span><button class='btn' data-cn='-1' aria-label='Previous course'>‹</button> <span class='sub'>${courseCardIndex + 1} of ${COURSES.length}</span> <button class='btn' data-cn='1' aria-label='Next course'>›</button></span></div><p style='font-size:18px;margin:10px 0'>${E(c[0])} ${E(c[1])}</p><div class='row' style='justify-content:space-between;align-items:flex-end'><div style='display:flex;gap:28px'><div><div class='sub'>Completion</div><div class='big'>${c[2]}%</div></div><div><div class='sub'>Remaining</div><div class='big'>${c[3]} lessons</div></div></div><button class='btn' data-v='lecture'>Continue learning</button></div></div>`;
};

const scheduleCard = () => `<div class='card'><div class='row' style='justify-content:space-between'><b>Upcoming classes</b><button class='btn' data-v='sched'>Open</button></div>${upcomingClasses(STUDENT_COURSE_CODES).slice(0, 3).map(c => `<div class='li'><div><b>${E(c.c)}</b><div class='sub'>${formatDate(c.d)} · ${E(c.time)}</div></div><span class='sub'>${E(c.room)}</span></div>`).join('') || `<p class='sub'>No classes scheduled.</p>`}</div>`;

const level = p => p >= 80 ? 'Excellent' : p >= 50 ? 'In progress' : p > 0 ? 'Getting started' : 'Not started';

pages.dash = () => {
    const rogue = currentRole === 'rogue', pending = Object.values(TEST_DATA).filter(t => !t.my_submission && t.status === 'Published'), alerts = NOTIFICATIONS.slice(0, 2), notes = NOTES.filter(n => n.basics_status === 'ready').slice(0, 3);
    return `<div class='row' style='justify-content:space-between;align-items:flex-end'><div><h1 style='margin:0'>Hello ${E(firstName())}</h1><p class='sub' style='margin:4px 0 0'>${DASH.concepts_mastered ? `You have mastered <b style='color:var(--cr)'>${DASH.concepts_mastered} Basics concept${DASH.concepts_mastered === 1 ? '' : 's'}</b>. Keep up the momentum.` : 'Open a Basics and prove your first concept.'}</p></div><div class='card' style='padding:8px 14px'><div class='sub'>${rogue ? 'Account' : 'Level'}</div><b>${rogue ? 'Independent' : E(ME.level || '')}</b></div></div>
<div class='two' style='margin-top:16px'><div class='stack'>
<div class='card'><div class='sub'>Recent achievements</div><div class='li' style='border:0;padding-bottom:0'><div><b>${DASH.streak_days ? DASH.streak_days + ' day streak' : 'No streak yet'}</b><div class='sub'>${DASH.streak_days ? 'Consistency is key.' : 'Study a concept today to start one.'}</div></div>${DASH.streak_days ? `<span class='b'>New</span>` : ''}</div></div>
${rogue ? '' : courseCard()}
<div class='grid'>${statProgressCard('Basics completion', (DASH.basics_completion || 0) + '%', level(DASH.basics_completion || 0), DASH.basics_completion || 0)}${rogue ? statProgressCard('Concepts started', String(DASH.units_started || 0), 'so far', Math.min(100, (DASH.units_started || 0) * 10)) : statProgressCard('Course completion', (DASH.course_completion || 0) + '%', level(DASH.course_completion || 0), DASH.course_completion || 0)}${statProgressCard('Average mastery', (DASH.average_mastery || 0) + '%', level(DASH.average_mastery || 0), DASH.average_mastery || 0)}</div>
<div class='card'><div class='row' style='justify-content:space-between'><b>Learning activity</b><span class='sub'>Dark: phases finished. Light: mastery checks.</span></div>${learningChart((DASH.activity || {}).active || [0, 0, 0, 0, 0, 0, 0], (DASH.activity || {}).review || [0, 0, 0, 0, 0, 0, 0])}</div>
${rogue ? '' : `<div class='row'><div class='card' style='flex:1 1 240px'><b>Quick actions</b><div class='chips' style='margin-top:10px'><button data-v='courses'>All courses</button><button data-v='basics'>Basics</button><button data-v='assign'>Assignments</button></div></div></div>`}
</div><div class='stack'>
<div class='card'><div class='row' style='justify-content:space-between'><b>Recent alerts</b><span class='b'>${unreadCount()}</span></div>${alerts.map(a => `<div class='li'><div><b>${E(a[1])}</b><div class='sub'>${E(a[2])}</div></div></div>`).join('') || `<p class='sub'>Nothing new.</p>`}</div>
${rogue ? '' : `<div class='card'><div class='row' style='justify-content:space-between'><b>Assignments</b><button class='btn' data-v='assign'>View all</button></div>${pending.slice(0, 3).map(t => `<div class='li'><div><b>${E(t.course_code)}</b><div class='sub'>${E(t.title)} · ${E(fmtDay(t.due_at))}</div></div><span class='b'>Pending</span></div>`).join('') || `<p class='sub'>You are all caught up.</p>`}</div>${scheduleCard()}`}
<div class='card'><b>${rogue ? 'Your notes' : 'Recent lessons'}</b><div class='chips' style='margin:10px 0'>${notes.map(n => `<button data-th='${E(n.id)}'>${E(n.title)}</button>`).join('') || `<span class='sub'>${rogue ? 'Add a note to get started.' : 'No lessons yet.'}</span>`}</div><button class='btn' style='width:100%' data-v='${rogue ? 'notes' : 'lecture'}'>${rogue ? 'Open My notes' : 'Open lessons'}</button></div>
<div class='card hero'><div class='sub'>Exam preparation</div><p>Practice questions built from your notes and your missed concepts.</p><button class='btn' disabled>Coming soon</button></div>
</div></div>`;
};

document.addEventListener('click', e => {
    const x = e.target.closest('[data-cn]');
    if (x && x.tagName === 'BUTTON' && COURSES.length) {
        const d = x.dataset.cn;
        courseCardIndex = (courseCardIndex + COURSES.length + +d) % COURSES.length;
        $('#cc').outerHTML = courseCard();
        $('#cc [data-cn="' + d + '"]').focus();
    }
});
