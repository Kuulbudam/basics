// ======================================================================
// router.js
// Switching between pages, the sidebar menu, and the back/forward buttons.
// ======================================================================

// ---- Sidebar menu (rebuilt on every page change) ----
// Atelier-style floating panel: brand, the role's main action, the menu, a
// divider, secondary items, then the person and quick controls at the bottom.
// It can be hidden completely (the panel button, or Ctrl/⌘ + \), and a small
// button brings it back. Both choices are remembered in this browser.
let sidebarRail = false, sidebarHidden = false;
try {
    sidebarRail = localStorage.getItem('basics-rail') === '1';
    sidebarHidden = localStorage.getItem('basics-sidehide') === '1';
}
catch (e) { /* storage can be blocked */ }

function setSidebarHidden(hide) {
    sidebarHidden = hide;
    sidebarRail = false;
    try {
        localStorage.setItem('basics-sidehide', hide ? '1' : '0');
        localStorage.setItem('basics-rail', '0');
    }
    catch (x) { /* ignore */ }
    renderSidebar();
    const b = $(hide ? '#sshow' : '[data-rail]');
    if (b) b.focus();
}

function renderSidebar() {
    const noSidebar = currentPage === 'lecture' || sidebarHidden;
    $('#app').classList.toggle('nolsb', noSidebar);
    document.body.classList.toggle('nolsb', noSidebar);
    document.body.classList.toggle('reading', currentPage === 'lecture');
    let show = $('#sshow');
    if (!show) {
        show = document.createElement('button');
        show.id = 'sshow';
        show.setAttribute('data-sshow', '');
        show.setAttribute('aria-label', 'Show sidebar');
        show.title = 'Show sidebar (' + (/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl') + ' + \\)';
        show.innerHTML = icon('panel');
        document.body.appendChild(show);
    }
    show.hidden = !(sidebarHidden && currentPage !== 'lecture');
    $('#app').classList.toggle('rail', sidebarRail);
    document.body.classList.toggle('rail', sidebarRail);
    const items = NAV_ITEMS[currentRole], main = items.filter(n => !SECONDARY_NAV.includes(n[0])), extra = items.filter(n => SECONDARY_NAV.includes(n[0]));
    const action = SIDEBAR_ACTION[currentRole], dark = rootEl.dataset.theme === 'dark';
    const who = (typeof ME !== 'undefined' && ME) ? ME : { name: ROLE_LABELS[currentRole] };
    const whoLine = currentRole === 'student' && who.level ? who.level + ' level' : (typeof SCHOOL !== 'undefined' && SCHOOL ? SCHOOL.name : ROLE_LABELS[currentRole]);
    const item = n => {
        const on = n[1] && n[1] === (PARENT_PAGE[currentPage] || currentPage), unread = n[0] === 'Notifications' ? unreadCount() : 0;
        return `<li class='n'><button class='nv${on ? ' on' : ''}' ${n[1] ? `data-v='${n[1]}'` : 'disabled'} aria-label='${n[0]}' title='${n[0]}' ${on ? 'aria-current=page' : ''}><span class='ic'>${icon(NAV_ICONS[n[0]] || 'grid')}</span><span class='lb'>${n[0]}${n[1] ? '' : ' <small>(soon)</small>'}</span>${unread ? `<span class='bd'>${unread}</span>` : ''}</button></li>`;
    };
    $('#side').innerHTML = `<div class='sbx-top'>${brandMark()}<span class='sbx-brand lb'>Basics</span><button class='sbx-tg' data-rail aria-label='Hide sidebar' title='Hide sidebar (${/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'} + \\)' aria-expanded='true'>${icon('panel')}</button></div><div class='sbx-role'>${ROLE_LABELS[currentRole]}</div>
${action ? `<button class='sbx-create' ${action[1]} aria-label='${action[0]}' title='${action[0]}'><span class='tile'>${icon(action[2], 16)}</span><span class='lb'>${action[0]}</span></button>` : ''}
${currentRole === 'admin' ? `<button class='sbx-create sbx-find' data-find aria-label='Search features' title='Search features (${/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'}+K)'><span class='tile'>${icon('search', 16)}</span><span class='lb'>Search features</span><small class='lb sbx-k'>${/Mac|iPhone|iPad/.test(navigator.platform) ? '⌘K' : 'Ctrl K'}</small></button>` : ''}
<div class='sbx-lab'>Menu</div><ul>${main.map(item).join('')}</ul>${extra.length ? `<div class='sbx-sep'></div><ul>${extra.map(item).join('')}</ul>` : ''}
<div class='sbx-bottom'><div class='sbx-me' title='${E(who.name)}'><span class='sbx-av'>${E(initialsOf(who.name).slice(0, 1))}</span><span class='lb'><b>${E(who.name)}</b><small>${E(whoLine)}</small></span></div>
<div class='sbx-icons'><button data-sbm aria-label='Switch light or dark mode' title='Light or dark mode'>${icon(dark ? 'sun' : 'moon')}</button><button data-sba aria-label='Switch theme colour' title='Theme colour'>${icon('palette')}</button><button data-out aria-label='Sign out' title='Sign out'>${icon('out')}</button></div></div>`;
    if (typeof renderMobileBars === 'function') renderMobileBars();
}

document.addEventListener('click', e => {
    const t = e.target;
    if (t.closest('[data-rail]')) {
        setSidebarHidden(true);
        return;
    }
    if (t.closest('[data-sshow]')) {
        setSidebarHidden(false);
        return;
    }
    // The sidebar's theme buttons drive the header controls (one source of truth).
    if (t.closest('[data-sbm]')) {
        window.themeOrigin = t.closest('[data-sbm]');  // reveal grows from this button
        $('header [data-mode]').click();
        return;
    }
    if (t.closest('[data-sba]')) {
        e.stopPropagation();
        $('header [data-acc]').click();
    }
});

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
    $('#role').textContent = ROLE_LABELS[r];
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

// Hover labels for the collapsed rail, drawn outside the rail so its scrolling never clips them.
(() => {
    const tip = document.createElement('div');
    tip.id = 'railtip';
    tip.hidden = true;
    document.body.appendChild(tip);
    addEventListener('mouseover', e => {
        const b = sidebarRail && e.target.closest && e.target.closest('#side .nv');
        if (!b) { tip.hidden = true; return; }
        const r = b.getBoundingClientRect();
        tip.textContent = b.getAttribute('aria-label') || '';
        tip.style.left = r.right + 10 + 'px';
        tip.style.top = r.top + r.height / 2 + 'px';
        tip.hidden = !tip.textContent;
    });
    $('#side') && $('#side').addEventListener('scroll', () => { tip.hidden = true; }, { passive: true });
    addEventListener('click', () => { tip.hidden = true; });
})();

// Ctrl/⌘ + \ hides or shows the sidebar (desktop).
addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === '\\' && typeof ME !== 'undefined' && ME && currentPage !== 'lecture') {
        e.preventDefault();
        setSidebarHidden(!sidebarHidden);
    }
});
