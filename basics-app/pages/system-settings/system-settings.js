// ======================================================================
// system-settings.js
// Admin system settings: school details, roles, and how data is kept apart.
// ======================================================================

pages.sys = () => {
    const s = (SCHOOL && SCHOOL.settings) || {};
    return pageHeader('System settings', 'School details, roles and data.') + `<div class='two'><div class='stack'><div class='card'><b>School</b><label class='fl'>School name<input id='sy-name' value='${E(SCHOOL ? SCHOOL.name : '')}' maxlength='120'></label><label class='fl'>Matric number prefix<input id='sy-prefix' value='${E(s.matric_prefix || '')}' maxlength='6' placeholder='e.g. VUG'></label><p class='sub'>The prefix starts the matric numbers made for new students.</p><button class='cta' data-sysave>Save settings</button></div><div class='card'><b>Roles and permissions</b>${table(['Role', 'Can'], [
        ['Student', 'Submit work, study Basics, take mastery checks'], ['Instructor', 'Write lessons, set tests, mark work, upload scripts'], ['Admin', 'Manage people, courses and settings']
    ])}</div></div><div class='card'><b>Data and privacy</b><p class='sub'>Your school has its own space. Its students, instructors, courses, lessons, tests, submissions and Basics can only be reached by people in your school. Other schools and independent learners cannot see them, and every request is checked against your school on the server.</p>${toggleRow('s3', 'Isolate data by school (always on)', 1).replace("type='checkbox'", "type='checkbox' disabled")}<p class='sub'>Scripts you upload are stored on the server. Ask your administrator how long they are kept.</p></div></div>`;
};

document.addEventListener('click', async e => {
    if (!e.target.closest('[data-sysave]'))
        return;
    const name = $('#sy-name').value.trim(), prefix = $('#sy-prefix').value.trim().toUpperCase();
    if (!name) {
        toast('Add a school name');
        return;
    }
    if (await attempt(() => api.put('/api/school', { name, settings: { matric_prefix: prefix } }), { success: 'Settings saved' }))
        await refreshData();
});
