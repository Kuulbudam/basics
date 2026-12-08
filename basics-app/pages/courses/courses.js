// ======================================================================
// courses.js
// Student Courses page: expandable list of enrolled courses (with the
// lessons the instructor has published) and the "Join a course" box.
// ======================================================================

let openCourseRow = 0;

let showAllCourses = false;

const lessonsOfCourse = id => NOTES.filter(n => n.course_id === id);

const courseRow = (i, c) => {
    const o = openCourseRow === i, lessons = lessonsOfCourse(c[5]), modules = [...new Set(lessons.map(n => n.module || 'Lessons'))];
    return `<div class='card' style='padding:14px 18px'><button class='acc2' data-ox='${i}' aria-expanded='${o}' style='align-items:center;margin:0'><span style='display:flex;gap:14px;align-items:center'><span class='sqb'></span><span><span style='font-size:11px;color:var(--cr);font-weight:600'>${E(c[0])}</span>${c[6] ? ` <span class='sp' title='A course from an earlier class: lessons to revise, no new work'>Earlier class · read only</span>` : ''}<br><b style='text-transform:uppercase'>${E(c[1])}</b></span></span><span style='display:flex;gap:14px;align-items:center'><span style='text-align:right'><span class='sub' style='font-size:11px'>PROGRESS</span><br><b style='color:var(--cr);font-size:13px'>${c[2]}% ${c[2] ? 'IN PROGRESS' : 'NOT STARTED'}</b></span><span style='width:110px'>${progressBar(c[2])}</span><span>${o ? '⌃' : '⌄'}</span></span></button>${o ? `<div style='margin-top:12px'>${modules.map(m => `<div class='sec'>${E(m.toUpperCase())}</div>${lessons.filter(n => (n.module || 'Lessons') === m).map(n => `<div class='li'><span>${n.lesson_done ? '✓ ' : ''}${E(n.title)}</span><button class='btn' data-th='${E(n.id)}'>${n.lesson_done ? 'Review' : 'Open'}</button></div>`).join('')}`).join('') || `<p class='sub'>Your instructor has not published any lessons yet.</p>`}<p class='sub'>${c[3]} lesson${c[3] === 1 ? '' : 's'} left</p></div>` : ''}</div>`;
};

pages.courses = () => {
    const done = COURSES.length ? Math.round(COURSES.reduce((a, c) => a + c[2], 0) / COURSES.length) : 0, c0 = courseById((COURSES[openCourseRow < 0 ? 0 : openCourseRow] || [])[5]);
    return heroHeader(E(ME.department || 'Student'), E(ME.level ? ME.level + ' level' : ''), 'Courses', 'These are all your currently enrolled courses.', done, 'OVERALL PROGRESS', `${done}% complete`) + `<div class='stack' style='margin-top:18px'>${COURSES.length ? (showAllCourses ? COURSES : COURSES.slice(0, 5)).map((c, i) => courseRow(i, c)).join('') : `<div class='card'>${SCHOOL ? (UNI() ? 'You are not in any course yet. Your courses appear here once your course registration is approved.' : 'You are not in any course yet. Your school adds you to your class’s courses.') : 'You are not in any course yet. Enter a join code on the right.'}</div>`}${COURSES.length > 5 ? `<button class='btn' data-sa>${showAllCourses ? 'Show fewer' : `Show all ${COURSES.length} courses`}</button>` : ''}</div><div class='two' style='margin-top:18px'><div class='card hero' style='padding:28px'><b style='font-size:18px'>Ready for your exam?</b><p class='sub'>Get a personalised assessment of your readiness, built from your notes and the concepts you have missed.</p><button class='btn' disabled>Coming soon</button></div><div class='stack'>${c0 ? `<div class='card'><b>Course instructor</b><p class='sub'>${E(c0.l)}</p></div>` : ''}${SCHOOL ? '' : `<div class='card'><b>Join a course</b><p class='sub'>Enter the code from your department or instructor.</p><input class='ci' id='jc' placeholder='e.g. GET2-AB12CD' aria-label='Course code' style='width:100%'><button class='cta' style='width:100%;margin-top:10px' data-jn>Join course</button><div id='jr'></div></div>`}</div></div>`;
};

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-jn]')) {
        const v = (($('#jc') || {}).value || '').trim();
        if (v.length < 4) {
            toast('Enter a valid course code');
            return;
        }
        const r = await attempt(() => api.post('/api/courses/join', { code: v }), { success: 'Course joined' });
        if (r) {
            showAllCourses = true;
            await refreshData();
        }
        return;
    }
    if (x = t.closest('[data-ox]')) {
        const i = +x.dataset.ox;
        openCourseRow = openCourseRow === i ? -1 : i;
        $('#v-courses').innerHTML = pages.courses();
        const b = $('#v-courses [data-ox="' + i + '"]');
        if (b)
            b.focus();
        return;
    }
    if (t.closest('[data-sa]')) {
        showAllCourses = !showAllCourses;
        rerenderPage('courses', 'courses');
    }
});
