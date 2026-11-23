// ======================================================================
// class-calendar.js
// Instructor class calendar: your classes for the next four weeks. Class
// times are set by your school administrator (Course management).
// ======================================================================

pages.icc = () => {
    const cl = upcomingClasses(TAUGHT_COURSE_CODES), now = new Date(), has = new Set(cl.filter(c => c.d.getMonth() === now.getMonth()).map(c => c.d.getDate())), f = (new Date(now.getFullYear(), now.getMonth(), 1).getDay() + 6) % 7, days = new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate();
    let g = ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map(x => `<b>${x}</b>`).join('') + '<i></i>'.repeat(f);
    for (let d = 1; d <= days; d++)
        g += `<span class='${d === now.getDate() ? 'today' : ''}'>${d}${has.has(d) ? '<i class=dot></i>' : ''}</span>`;
    return pageHeader('Class calendar', 'Your classes for the next four weeks. Your administrator sets the weekly class times.') + `<div class='two'><div class='stack'>${cl.slice(0, 12).map(c => `<div class='card'>${listRow(E(c.c + ' ' + c.t), `${formatDate(c.d)} · ${E(c.time)} · ${E(c.room || 'Location to be confirmed')}`, E(c.c), '')}</div>`).join('') || `<div class='card'>No classes are scheduled. Ask your administrator to add class times to your courses.</div>`}</div><div class='card'><b>${monthLabel()}</b><div class='cal'>${g}</div><p class='sub'>Dots mark days you teach.</p></div></div>`;
};
