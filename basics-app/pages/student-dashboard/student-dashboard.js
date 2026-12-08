// ======================================================================
// student-dashboard.js
// Student / rogue learner dashboard (Overview), built from the learner's
// own progress.
// ======================================================================

let courseCardIndex = 0;

const firstName = () => String((ME && ME.name) || '').split(' ')[0] || 'there';

// Built from the same parts as every other card: a header row, the course,
// numbers styled like the stat tiles, the standard progress bar and button.
const courseCard = () => {
    if (!COURSES.length)
        return `<div class='card cc3' id='cc'><b>No courses yet</b>${SCHOOL ? `<p class='sub'>${UNI() ? 'Your courses appear here once your course registration is approved.' : 'Your school adds you to your class’s courses.'}</p>${UNI() ? `<button class='btn p' data-v='ureg'>Register courses</button>` : ''}` : `<p class='sub'>Join a course with the code from your instructor.</p><button class='btn p' data-v='courses'>Join a course</button>`}</div>`;
    courseCardIndex = Math.min(courseCardIndex, COURSES.length - 1);
    const c = COURSES[courseCardIndex], done = c[2] || 0, left = c[3] || 0, total = done >= 100 ? left : Math.round(left / (1 - done / 100)) || left;
    return `<div class='card cc3' id='cc'><div class='row' style='justify-content:space-between;align-items:center'><b>${courseCardIndex ? 'Enrolled course' : 'Active course'}</b><span class='cc3-nav'><button class='btn' data-cn='-1' aria-label='Previous course'>${icon('left', 16)}</button><span class='sub'>${courseCardIndex + 1} of ${COURSES.length}</span><button class='btn' data-cn='1' aria-label='Next course'>${icon('right', 16)}</button></span></div>
<div class='cc3-id'><span class='cc3-code'>${E(c[0])}</span><span class='sub'>${E(c[1])}</span></div>
<div class='cc3-stats'><div><div class='sub'>Completion</div><div class='big'>${done}%</div></div><div><div class='sub'>Lessons left</div><div class='big'>${left}${total ? ` <span class='sub'>of ${total}</span>` : ''}</div></div><div><div class='sub'>Average mastery</div><div class='big'>${c[4] || 0}%</div></div><button class='btn p' data-v='lecture'>Continue learning</button></div>
${progressBar(done)}</div>`;
};

const scheduleCard = () => `<div class='card'><div class='row' style='justify-content:space-between'><b>Upcoming classes</b><button class='btn' data-v='sched'>Open</button></div>${upcomingClasses(STUDENT_COURSE_CODES).slice(0, 3).map(c => `<div class='li'><div><b>${E(c.c)}</b><div class='sub'>${formatDate(c.d)} · ${E(c.time)}</div></div><span class='sub'>${E(c.room)}</span></div>`).join('') || `<p class='sub'>No classes scheduled.</p>`}</div>`;

const level = p => p >= 80 ? 'Excellent' : p >= 50 ? 'In progress' : p > 0 ? 'Getting started' : 'Not started';

// University students: each registered course's attendance and test average this semester.
const semesterCard = () => {
    const d = load('umine', '/api/school/uni/me', 'dash');
    if (!d || d.error || !d.attendance || !d.attendance.length) return '';
    return `<div class='card'><div class='row' style='justify-content:space-between'><b>This semester</b><button class='btn' data-v='umine'>Results</button></div>${d.attendance.map(a => `<div class='li'><div><b>${E(a.code)}</b><div class='sub'>${E(a.title)}${a.test_average != null ? ` · tests ${a.test_average}%` : ''}</div></div>${a.rate == null ? `<span class='sub'>Not marked</span>` : pill(a.rate + '% present', a.rate < d.min_attendance ? 'bad' : a.rate < 85 ? 'wait' : 'ok')}</div>`).join('')}</div>`;
};

pages.dash = () => {
    const rogue = currentRole === 'rogue', pending = Object.values(TEST_DATA).filter(t => !t.my_submission && t.status === 'Published'), alerts = NOTIFICATIONS.slice(0, 2), notes = NOTES.filter(n => n.basics_status === 'ready').slice(0, 3);
    return `<div class='row' style='justify-content:space-between;align-items:flex-end'><div><h1 style='margin:0'>Hello ${E(firstName())}</h1><p class='sub' style='margin:4px 0 0'>${DASH.concepts_mastered ? `You have mastered <b style='color:var(--cr)'>${DASH.concepts_mastered} Basics concept${DASH.concepts_mastered === 1 ? '' : 's'}</b>. Keep up the momentum.` : 'Open a Basics and prove your first concept.'}</p></div><div class='card' style='padding:8px 14px'><div class='sub'>${rogue ? 'Account' : 'Level'}</div><b>${rogue ? 'Independent' : E(ME.level || '')}</b></div></div>
<div class='two' style='margin-top:16px'><div class='stack'>
<div class='card streak'><div class='sub'>Recent achievements</div><div class='li' style='border:0;padding-bottom:0'><div><b>${DASH.streak_days ? DASH.streak_days + ' day streak' : 'No streak yet'}</b><div class='sub'>${DASH.streak_days ? 'Consistency is key.' : 'Study a concept today to start one.'}</div></div>${DASH.streak_days ? `<span class='b'>New</span>` : ''}</div></div>
${rogue ? '' : courseCard()}
${!rogue && SCHOOL && UNI() ? semesterCard() : ''}
<div class='grid'>${statProgressCard('Basics completion', (DASH.basics_completion || 0) + '%', level(DASH.basics_completion || 0), DASH.basics_completion || 0)}${rogue ? statProgressCard('Concepts started', String(DASH.units_started || 0), 'so far', Math.min(100, (DASH.units_started || 0) * 10)) : statProgressCard('Course completion', (DASH.course_completion || 0) + '%', level(DASH.course_completion || 0), DASH.course_completion || 0)}${statProgressCard('Average mastery', (DASH.average_mastery || 0) + '%', level(DASH.average_mastery || 0), DASH.average_mastery || 0)}</div>
<div class='card'><div class='ach-head'><b>Learning activity</b><span class='ach-key'><span><i></i>Phases finished</span><span><i class='kb'></i>Mastery checks</span></span></div>${activityChart((DASH.activity || {}).active || [0, 0, 0, 0, 0, 0, 0], (DASH.activity || {}).review || [0, 0, 0, 0, 0, 0, 0], { int: true, la: 'Phases', lb: 'Mastery checks', sa: 'Phases this week', sb: 'Mastery checks' })}</div>
${rogue ? '' : `<div class='row'><div class='card' style='flex:1 1 240px'><b>Quick actions</b><div class='chips' style='margin-top:10px'><button data-v='courses'>All courses</button><button data-v='basics'>Basics</button><button data-v='assign'>Assignments</button></div></div></div>`}
</div><div class='stack'>
<div class='card'><div class='row' style='justify-content:space-between'><b>Recent alerts</b><span class='b'>${unreadCount()}</span></div>${alerts.map(a => `<div class='li'><div><b>${E(a[1])}</b><div class='sub'>${E(a[2])}</div></div></div>`).join('') || `<p class='sub'>Nothing new.</p>`}</div>
${rogue ? '' : `<div class='card'><div class='row' style='justify-content:space-between'><b>Assignments</b><button class='btn' data-v='assign'>View all</button></div>${pending.slice(0, 3).map(t => `<div class='li'><div><b>${E(t.course_code)}</b><div class='sub'>${E(t.title)} · ${E(fmtDay(t.due_at))}</div></div><span class='b'>Pending</span></div>`).join('') || `<p class='sub'>You are all caught up.</p>`}</div>${scheduleCard()}`}
<div class='card'><b>${rogue ? 'Your notes' : 'Recent lessons'}</b><div class='chips' style='margin:10px 0'>${notes.map(n => `<button data-th='${E(n.id)}'>${E(n.title)}</button>`).join('') || `<span class='sub'>${rogue ? 'Add a note to get started.' : 'No lessons yet.'}</span>`}</div><button class='btn' style='width:100%' data-v='${rogue ? 'notes' : 'lecture'}'>${rogue ? 'Open threads' : 'Open lessons'}</button></div>
${!rogue && SCHOOL ? `<div class='card hero'><div class='sub'>Exam preparation</div><p>Past WAEC, NECO and JAMB questions and your ${UNI() ? 'university' : 'school'}'s own past papers. Basics are built on what you miss.</p><button class='btn' data-v='prep'>Practise now</button></div>` : ''}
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
