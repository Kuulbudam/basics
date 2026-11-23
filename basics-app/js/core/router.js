// ======================================================================
// router.js
// Switching between pages, the sidebar menu, and the back/forward buttons.
// ======================================================================

// ---- Sidebar menu (rebuilt on every page change) ----
function renderSidebar() {
    $('#app').classList.toggle('nolsb', currentPage === 'lecture');
    $('#side').innerHTML = `<h2>Basics</h2><div class='sub' style='margin:0 6px 14px'>${ROLE_LABELS[currentRole]}${typeof SCHOOL !== 'undefined' && SCHOOL ? ' · ' + escapeHtml(SCHOOL.name) : ''}</div><ul>${NAV_ITEMS[currentRole].map(n => {
        const on = n[1] && n[1] === (PARENT_PAGE[currentPage] || currentPage);
        return `<li class='n'><button class='nv${on ? ' on' : ''}' ${n[1] ? `data-v='${n[1]}'` : 'disabled'} aria-label='${n[0]}' ${on ? 'aria-current=page' : ''}><span class='ic'>${icon(NAV_ICONS[n[0]] || 'grid')}</span><span class='lb'>${n[0]}${n[1] ? '' : ' <small>(soon)</small>'}</span></button></li>`;
    }).join('')}</ul>`;
}

// ---- Navigation history for the back / forward buttons ----
const navHistory = [], historyState = { p: -1, nb: false }, updateHistoryButtons = () => {
    $('[data-hb]').disabled = historyState.p <= 0;
    $('[data-hf]').disabled = historyState.p >= navHistory.length - 1;
};
// Show a page. `fromThread` is only used by the Basics page (see openLessonBasics).
function showPage(v, k) {
    // 1. Remember the page in the back/forward history (unless we are replaying it).
    if (!historyState.nb) {
        navHistory.splice(historyState.p + 1);
        navHistory.push([v, k]);
        historyState.p = navHistory.length - 1;
    }
    // 2. The Basics page starts on its list again, unless opened from a thread.
    if (v === 'basics' && !k)
        inBasicsFlow = false;
    // 3. Swap which <main> is visible and fill it with the page HTML.
    currentPage = v;
    document.querySelectorAll('.view').forEach(m => m.classList.remove('on'));
    const m = $('#v-' + v);
    if (pages[v])
        m.innerHTML = pages[v]();
    m.classList.add('on');
    renderSidebar();
    window.scrollTo(0, 0);
    updateHistoryButtons();
}
// Sign in as a role: reset history, show the role badge, open its first page.
function setRole(r) {
    navHistory.length = 0;
    historyState.p = -1;
    currentRole = r;
    $('#role').textContent = ROLE_LABELS[r] + (typeof ME !== 'undefined' && ME ? ' · ' + ME.name : '');
    showPage(DEFAULT_PAGE[r]);
}
// Re-draw one page in place (after its data changed).
const rerenderPage = (id, v) => {
    $('#v-' + id).innerHTML = pages[v]();
};

// ---- Clicks ----
document.addEventListener('click', e => {
    const t = e.target;
    let x = t.closest("[data-v]");
    if (x) {
        showPage(x.dataset.v);
        return;
    }
});

document.addEventListener('click', e => {
    const t = e.target;
    if (t.closest('[data-hb]') && historyState.p > 0) {
        historyState.p--;
        historyState.nb = true;
        showPage(...navHistory[historyState.p]);
        historyState.nb = false;
        updateHistoryButtons();
    }
    if (t.closest('[data-hf]') && historyState.p < navHistory.length - 1) {
        historyState.p++;
        historyState.nb = true;
        showPage(...navHistory[historyState.p]);
        historyState.nb = false;
        updateHistoryButtons();
    }
});
