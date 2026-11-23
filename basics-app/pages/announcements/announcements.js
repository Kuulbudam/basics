// ======================================================================
// announcements.js
// Instructor announcements: send a message to the students of your courses.
// ======================================================================

pages.ann = () => pageHeader('Announcements', 'Send updates to your classes.') + `<div class='grid' style='margin-bottom:16px'>${statCard('Announcements sent', ANNOUNCEMENTS.length)}${statCard('Students reached', STATS.students || 0)}${statCard('Courses', SCHOOL_COURSES.length)}</div><div class='two'><div class='card'><b>New announcement</b><p class='sub'>Students get it as a notification.</p><div class='sub' style='margin:8px 0'>Send to</div>${SCHOOL_COURSES.map(c => `<div class='li'><label for='ac-${E(c.id)}'>${E(c.c)} · ${E(c.t)}</label><input id='ac-${E(c.id)}' type='checkbox' data-anc='${E(c.id)}' checked></div>`).join('') || `<p class='sub'>You have no courses yet.</p>`}<label class='fl'>Title<input id='an-t' maxlength='120' placeholder='Announcement title'></label><label class='fl'>Message<textarea class='ans' id='an-m' placeholder='Write your message here'></textarea></label><button class='cta' data-an-send>Send announcement</button></div><div class='stack'><div class='card'><b>Recent history</b>${ANNOUNCEMENTS.map(a => listRow(E(a.title), E(a.course) + ' · ' + E(fmtDay(a.created_at)), 'Sent', '')).join('') || `<p class='sub'>Nothing sent yet.</p>`}</div></div></div>`;

document.addEventListener('click', async e => {
    if (!e.target.closest('[data-an-send]'))
        return;
    const ids = [...document.querySelectorAll('[data-anc]')].filter(c => c.checked).map(c => c.dataset.anc), title = $('#an-t').value.trim(), body = $('#an-m').value.trim();
    if (!ids.length || !title || !body) {
        toast('Choose a course and add a title and a message');
        return;
    }
    const r = await attempt(() => api.post('/api/announcements', { course_ids: ids, title, body }));
    if (r) {
        toast(`Sent to ${r.sent_to} student${r.sent_to === 1 ? '' : 's'}`);
        await refreshData();
    }
});
