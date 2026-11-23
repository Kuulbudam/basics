// ======================================================================
// schedule.js
// Student class schedule for the next two weeks.
// ======================================================================

pages.sched = () => {
    const horizon = new Date(startOfToday().getTime() + 14 * 86400000), list = upcomingClasses(STUDENT_COURSE_CODES).filter(c => c.d < horizon);
    return pageHeader('Schedule', 'Your classes for the next two weeks, set by your school.') + `<div class='two'><div class='stack'>${list.map(c => `<div class='card'>${listRow(E(c.c + ' ' + c.t), `${formatDate(c.d)} · ${E(c.time)} · ${E(c.room)}`, NOTE_ASSIGNMENTS[c.k] ? 'Note: ' + E(NOTE_ASSIGNMENTS[c.k]) : 'No note yet', '')}</div>`).join('') || `<div class='card'>No classes are scheduled for the next two weeks.</div>`}</div><div class='card'><b>${monthLabel()}</b>${calendarGrid()}</div></div>`;
};
