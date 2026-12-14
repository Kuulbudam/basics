// ======================================================================
// mobile.js
// On phones (≤ 820px wide) Basics looks like a mobile app: a slim top bar
// with the page title, a bottom tab bar with the four most-used pages, and a
// "More" sheet holding every other page, the role's main action, theme and
// sign out. Desktop keeps the sidebar; these bars are hidden there by CSS.
// ======================================================================

// The tabs each role sees first (the rest of their menu lives under "More").
const MOBILE_TABS = {
    student: ['dash', 'courses', 'basics', 'assign'],
    rogue: ['dash', 'lcourses', 'basics', 'lscripts'],
    instructor: ['inst', 'lectures', 'tlist', 'sublist'],
    parent: ['phome', 'pfees', 'alerts', 'profile'],
    admin: ['sdash', 'sstud', 'sfees', 'sres'],
    staff: ['sme', 'sfees', 'satt', 'sres'],
};
let mobileSheetOpen = false;

function mobileTabs() {
    const items = (NAV_ITEMS[currentRole] || []).filter(n => n[1]);
    const want = MOBILE_TABS[currentRole] || [];
    const picked = want.map(v => items.find(n => n[1] === v)).filter(Boolean);
    for (const n of items) {
        if (picked.length >= 4) break;
        if (!picked.includes(n) && !SECONDARY_NAV.includes(n[0])) picked.push(n);
    }
    return picked.slice(0, 4);
}

function renderMobileBars() {
    let top = $('#mtop'), tab = $('#mtab');
    if (!top) {
        top = document.createElement('div'); top.id = 'mtop'; document.body.appendChild(top);
        tab = document.createElement('nav'); tab.id = 'mtab'; tab.setAttribute('aria-label', 'Main'); document.body.appendChild(tab);
    }
    const page = PARENT_PAGE[currentPage] || currentPage;
    const items = NAV_ITEMS[currentRole] || [];
    const here = items.find(n => n[1] === page);
    const tabs = mobileTabs();
    const inTabs = tabs.some(n => n[1] === page);
    const who = (typeof ME !== 'undefined' && ME) ? ME : { name: ROLE_LABELS[currentRole] || '' };
    const unread = typeof unreadCount === 'function' ? unreadCount() : 0;
    const action = SIDEBAR_ACTION[currentRole];
    top.innerHTML = `<div class='mt-in'>${navHistory.length > 1 && historyState.p > 0 && !inTabs ? `<button class='mt-ic' data-hb aria-label='Go back'>${icon('left', 20)}</button>` : brandMark('mt-mk')}
<b class='mt-title'>${E(here ? here[0] : (typeof SCHOOL !== 'undefined' && SCHOOL ? SCHOOL.name : 'Basics'))}</b>
${currentRole === 'admin' ? `<button class='mt-ic' data-find aria-label='Search features'>${icon('search', 20)}</button>` : ''}
${action ? `<button class='mt-ic mt-act' ${action[1]} aria-label='${action[0]}'>${icon(action[2], 18)}</button>` : ''}
<button class='mt-av' data-msheet aria-label='Menu and account'>${E(initialsOf(who.name).slice(0, 1))}${unread ? `<span class='mt-dot'></span>` : ''}</button></div>`;
    tab.innerHTML = tabs.map(n => {
        const on = n[1] === page;
        const bd = n[0] === 'Notifications' && unread ? `<span class='mtb-bd'>${unread}</span>` : '';
        return `<button class='mtb${on ? ' on' : ''}' data-v='${n[1]}' ${on ? 'aria-current=page' : ''}><span class='mtb-ic'>${icon(NAV_ICONS[n[0]] || 'grid', 22)}${bd}</span><span class='mtb-l'>${E(shortLabel(n[0]))}</span></button>`;
    }).join('') + `<button class='mtb${!inTabs && here ? ' on' : ''}' data-msheet aria-label='More'><span class='mtb-ic'>${icon('grid', 22)}${unread && !tabs.some(n => n[0] === 'Notifications') ? `<span class='mtb-bd'>${unread}</span>` : ''}</span><span class='mtb-l'>More</span></button>`;
    if (mobileSheetOpen) drawMobileSheet();
}

const shortLabel = l => ({ 'School overview': 'Overview', 'University overview': 'Overview', 'Student progress': 'Progress', 'Class calendar': 'Calendar', 'Upload scripts': 'Scripts', 'Course catalogue': 'Catalogue', 'Lecture attendance': 'Attendance', 'School office': 'Office', 'School notices': 'Notices', 'My requests': 'Requests', 'User management': 'Users', 'System settings': 'Settings', 'Report cards': 'Reports' }[l] || l);

function drawMobileSheet() {
    let sh = $('#msheet');
    if (!sh) { sh = document.createElement('div'); sh.id = 'msheet'; document.body.appendChild(sh); }
    const page = PARENT_PAGE[currentPage] || currentPage;
    const who = (typeof ME !== 'undefined' && ME) ? ME : { name: ROLE_LABELS[currentRole] || '' };
    const school = typeof SCHOOL !== 'undefined' && SCHOOL ? SCHOOL.name : '';
    const action = SIDEBAR_ACTION[currentRole], dark = rootEl.dataset.theme === 'dark';
    const unread = typeof unreadCount === 'function' ? unreadCount() : 0;
    const items = (NAV_ITEMS[currentRole] || []).filter(n => n[1]);
    sh.innerHTML = `<div class='ms-scrim' data-msclose></div><div class='ms-box' role='dialog' aria-modal='true' aria-label='Menu'><div class='ms-grab'></div>
<div class='ms-me'><span class='sbx-av'>${E(initialsOf(who.name).slice(0, 1))}</span><div><b>${E(who.name)}</b><small>${E(ROLE_LABELS[currentRole] || '')}${school ? ' · ' + E(school) : ''}</small></div></div>
${action || currentRole === 'admin' ? `<div class='ms-acts'>${action ? `<button class='btn p' ${action[1]}>${icon(action[2], 16)} ${action[0]}</button>` : ''}${currentRole === 'admin' ? `<button class='btn p' data-find>${icon('search', 16)} Search features</button>` : ''}</div>` : ''}
<div class='ms-grid'>${items.map(n => `<button class='ms-it${n[1] === page ? ' on' : ''}' data-v='${n[1]}'><span class='ms-ic'>${icon(NAV_ICONS[n[0]] || 'grid', 22)}${n[0] === 'Notifications' && unread ? `<span class='mtb-bd'>${unread}</span>` : ''}</span><span>${E(shortLabel(n[0]))}</span></button>`).join('')}</div>
<div class='ms-row'><button class='btn' data-sbm>${icon(dark ? 'sun' : 'moon', 16)} ${dark ? 'Light' : 'Dark'} mode</button><button class='btn' data-sba>${icon('palette', 16)} Colour</button><button class='btn' data-out>${icon('out', 16)} Sign out</button></div></div>`;
    requestAnimationFrame(() => sh.classList.add('open'));
}

function closeMobileSheet() {
    mobileSheetOpen = false;
    const sh = $('#msheet');
    if (!sh) return;
    sh.classList.remove('open');
    setTimeout(() => { if (!mobileSheetOpen) sh.remove(); }, 220);
}

document.addEventListener('click', e => {
    const t = e.target;
    if (t.closest('[data-msheet]')) { mobileSheetOpen = true; drawMobileSheet(); return; }
    if (t.closest('[data-msclose]')) { closeMobileSheet(); return; }
    // Anything chosen inside the sheet (a page, an action, sign out) closes it.
    if (t.closest('#msheet [data-v], #msheet [data-find], #msheet [data-out], #msheet .ms-acts button')) closeMobileSheet();
}, true);

addEventListener('keydown', e => { if (e.key === 'Escape' && mobileSheetOpen) closeMobileSheet(); });
