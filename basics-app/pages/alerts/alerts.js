// ======================================================================
// alerts.js
// Notifications page.
// ======================================================================

pages.alerts = () => `<h1 style='margin:0'>Notifications</h1><p class='sub'>Updates from your courses and Basics.</p><div class='two' style='margin-top:16px'><div class='stack'>${['Today', 'Yesterday', 'Last week', 'Earlier'].map(g => ({ g, list: NOTIFICATIONS.filter(a => a[0] === g) })).filter(x => x.list.length).map(x => `<div class='card'><b>${x.g}</b>${x.list.map(a => `<div class='li'><div><b>${E(a[1])}</b>${a[4] ? ` <span class='b'>New</span>` : ''}<div class='sub'>${E(a[2])}</div></div><span class='sub'>${E(a[3])}</span></div>`).join('')}</div>`).join('') || `<div class='card'>No notifications yet.</div>`}</div><div class='stack'><div class='card'><b>Summary</b><div class='li'><span>Unread</span><span class='b'>${unreadCount()} new</span></div><div class='li'><span>Total</span><b>${NOTIFICATIONS.length}</b></div><button class='btn' data-ra style='width:100%'>Mark all as read</button></div></div></div>`;

document.addEventListener('click', async e => {
    if (e.target.closest('[data-ra]')) {
        if (await attempt(() => api.post('/api/notifications/read-all'))) {
            NOTIFICATIONS.forEach(a => a[4] = 0);
            $('#v-alerts').innerHTML = pages.alerts();
        }
    }
});
