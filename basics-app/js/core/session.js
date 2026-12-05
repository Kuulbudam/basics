// ======================================================================
// session.js
// Signing in and out, loading everything after sign-in, and keeping the
// screens fresh while the server works in the background.
// ======================================================================

let pollTimer = null, lastProcessing = '', lastUnread = -1;

async function loadAll() {
    const data = await api.get('/api/bootstrap');
    hydrate(data);
    return data;
}

// Re-draw the page that is showing (after data changed).
function redraw() {
    if (pages[currentPage] && $('#v-' + currentPage))
        $('#v-' + currentPage).innerHTML = pages[currentPage]();
}

// Fetch fresh data, then re-draw. Returns false if the server could not be reached.
async function refreshData({ draw = true } = {}) {
    try {
        await loadAll();
    }
    catch (e) {
        if (e.status !== 401)
            toast(e.message);
        return false;
    }
    if (draw)
        redraw();
    schedulePoll();
    return true;
}

// ---------------------------------------------------------------- background work
const isBusy = () => SUBMISSIONS.some(s => s[4] === 'processing') || NOTES.some(n => n.basics_status === 'processing')
    || LEARNER_SCRIPTS.some(s => s.status === 'processing');

// Pages that are safe to re-draw automatically (they have no half-typed forms).
const AUTO_REDRAW = ['sublist', 'tlist', 'lectures', 'notes', 'assign', 'inst', 'upl', 'alerts', 'lcourses', 'lcourse', 'lscripts'];

// While something is processing, ask the server a cheap question every few
// seconds ("what is still processing?") and reload everything only when the
// answer changes. The wait grows when nothing changes, and polling pauses
// while the tab is hidden.
function schedulePoll(delay = 4000) {
    clearTimeout(pollTimer);
    if (!ME || !isBusy())
        return;
    pollTimer = setTimeout(async () => {
        if (!ME)
            return;
        if (document.hidden) {
            schedulePoll(delay);
            return;
        }
        let status;
        try {
            status = await api.get('/api/status');
        }
        catch (e) {
            schedulePoll(Math.min(delay * 2, 60000));
            return;
        }
        const key = status.processing.join(',');
        if (key === lastProcessing && status.unread === lastUnread) {
            schedulePoll(Math.min(delay + 2000, 20000));
            return;
        }
        lastProcessing = key;
        lastUnread = status.unread;
        const ok = await refreshData({ draw: false });
        const typing = document.activeElement && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
        if (ok && !typing && AUTO_REDRAW.includes(currentPage))
            redraw();
    }, delay);
}

document.addEventListener('visibilitychange', () => {
    if (!document.hidden && ME && isBusy())
        schedulePoll(500);
});

// ---------------------------------------------------------------- sign in / out
async function startSession({ loaded = false } = {}) {
    if (!loaded)
        await loadAll();
    $('#login').style.display = 'none';
    $('#land').style.display = 'none';
    Object.keys(SC).forEach(k => delete SC[k]);       // school page data belongs to the last person
    setRole(ME.role);
    checkReturnedPayment();
    lastProcessing = '';
    lastUnread = -1;
    if (ME.must_change_password)
        onMustChangePassword();
    schedulePoll();
}

function clearSession() {
    clearTimeout(pollTimer);
    ME = null;
    SCHOOL = null;
    USERS = []; STAFF = []; COURSES = []; SCHOOL_COURSES = []; TESTS = []; SUBMISSIONS = []; NOTIFICATIONS = [];
    NOTES = []; FLOWS = []; UNITS = {}; NOTE_DATA = {}; ANALYTICS = {};
    document.querySelectorAll('main.view').forEach(v => { v.innerHTML = ''; });
}

async function signOut() {
    try {
        await api.post('/api/auth/logout');
    }
    catch (e) { /* the session may already be gone; sign out anyway */ }
    clearSession();
    $('#login').style.display = 'flex';
    if (typeof showLoginStep === 'function')
        showLoginStep(1);
}

onSessionExpired = message => {
    if (!ME)
        return;
    clearSession();
    $('#login').style.display = 'flex';
    if (typeof showLoginStep === 'function')
        showLoginStep(1);
    toast(message || 'Please sign in again.');
};

onMustChangePassword = () => {
    $('#login').style.display = 'flex';
    if (typeof showLoginStep === 'function')
        showLoginStep(6);
};

// Come back to a signed-in session after a page refresh (the cookie is sent automatically).
async function resumeSession() {
    try {
        await loadAll();
    }
    catch (e) {
        return false;
    }
    await startSession({ loaded: true });
    return true;
}
