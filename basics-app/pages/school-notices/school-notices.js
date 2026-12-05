// ======================================================================
// school-notices.js
// School-wide announcements to everyone, staff, parents or students. Each
// person gets it in their notifications; "everyone" also shows on dashboards.
// ======================================================================

pages.sann = () => pageHeader('School notices', 'Send a message to the whole school or one group.') +
    `<div class='card sann'><form class='sform' data-annsend><div class='sgrid'>${fieldHtml({ key: 'title', label: 'Title', required: true })}${fieldHtml({ key: 'audience', label: 'Send to', type: 'select', options: ['everyone', 'staff', 'parents', 'students'], required: true }, 'everyone')}${fieldHtml({ key: 'body', label: 'Message', type: 'longtext', required: true })}</div><div class='sform-foot'><button class='btn p' type='submit'>Send notice</button></div></form></div>`;

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-annsend]');
    if (!f) return;
    e.preventDefault();
    const r = await attempt(() => api.post('/api/school/announce', formValues(f)));
    if (r) { toast(`Sent to ${r.sent_to} people`); f.reset(); }
});
