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
    return `<div class='card' style='padding:14px 18px'><button class='acc2' data-ox='${i}' aria-expanded='${o}' style='align-items:center;margin:0'><span style='display:flex;gap:14px;align-items:center'><span class='sqb'></span><span><span style='font-size:11px;color:var(--cr);font-weight:600'>${E(c[0])}</span>${c[6] ? ` <span class='sp' title='A course from an earlier class: lessons to revise, no new work'>Earlier class · read only</span>` : ''}<br><b style='text-transform:uppercase'>${E(c[1])}</b></span></span><span style='display:flex;gap:14px;align-items:center'><span style='text-align:right'><span class='sub' style='font-size:11px'>PROGRESS</span><br><b style='color:var(--cr);font-size:13px'>${c[8] ? `${c[7]} OF ${c[8]} LESSON${c[8] === 1 ? '' : 'S'} · ${c[2]}%` : 'NO LESSONS YET'}</b>${c[9] ? `<br><span class='sub' style='font-size:11.5px'>${c[10]} of ${c[9]} key concepts mastered</span>` : ''}</span><span style='width:110px'>${progressBar(c[2])}</span><span>${o ? '⌃' : '⌄'}</span></span></button>${o ? `<div style='margin-top:12px'>${modules.map(m => `<div class='sec'>${E(m.toUpperCase())}</div>${lessons.filter(n => (n.module || 'Lessons') === m).map(n => `<div class='li'><span>${n.lesson_done ? '✓ ' : ''}${E(n.title)}</span><button class='btn' data-th='${E(n.id)}'>${n.lesson_done ? 'Review' : 'Open'}</button></div>`).join('')}`).join('') || `<p class='sub'>Your instructor has not published any lessons yet.</p>`}<p class='sub'>${!c[8] ? '' : c[3] ? `${c[3]} lesson${c[3] === 1 ? '' : 's'} to go. Press “Mark as complete” at the end of each lesson.` : 'All published lessons done. New ones appear here as your teacher adds them.'}${c[9] ? ` <button class='slink' data-v='basics'>Practise Basics (${c[10]}/${c[9]} mastered)</button>` : ''}</p></div>` : ''}</div>`;
};

pages.courses = () => {
    // overall progress averages only current courses that have lessons
    const withLessons = COURSES.filter(c => c[8] && !c[6]), done = withLessons.length ? Math.round(withLessons.reduce((a, c) => a + c[2], 0) / withLessons.length) : 0, c0 = courseById((COURSES[openCourseRow < 0 ? 0 : openCourseRow] || [])[5]);
    return heroHeader(E(ME.department || 'Student'), E(ME.level ? ME.level + ' level' : ''), 'Courses', 'These are all your currently enrolled courses.', done, 'OVERALL PROGRESS', `${done}% complete`) + `<div class='stack' style='margin-top:18px'>${COURSES.length ? (showAllCourses ? COURSES : COURSES.slice(0, 5)).map((c, i) => courseRow(i, c)).join('') : `<div class='card'>${SCHOOL ? (UNI() ? 'You are not in any course yet. Your courses appear here once your course registration is approved.' : 'You are not in any course yet. Your school adds you to your class’s courses.') : 'You are not in any course yet. Enter a join code on the right.'}</div>`}${COURSES.length > 5 ? `<button class='btn' data-sa>${showAllCourses ? 'Show fewer' : `Show all ${COURSES.length} courses`}</button>` : ''}</div><div class='two' style='margin-top:18px'>${SCHOOL ? `<div class='card hero' style='padding:28px'><b style='font-size:18px'>Ready for your exam?</b><p class='sub'>Practise WAEC, NECO and JAMB questions and your ${UNI() ? 'university' : 'school'}'s own past papers. Objective answers are marked at once, and Basics are built on what you miss.</p><button class='btn' data-v='prep'>Go to Exam prep</button></div>` : '<div></div>'}<div class='stack'>${c0 ? `<div class='card'><b>Course instructor</b><p class='sub'>${E(c0.l)}</p></div>` : ''}${SCHOOL ? '' : `<div class='card'><b>Join a course</b><p class='sub'>Enter the code from your department or instructor.</p><input class='ci' id='jc' placeholder='e.g. GET2-AB12CD' aria-label='Course code' style='width:100%'><button class='cta' style='width:100%;margin-top:10px' data-jn>Join course</button><div id='jr'></div></div>`}</div></div>`;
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
