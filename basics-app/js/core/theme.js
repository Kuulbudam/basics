// ======================================================================
// theme.js
// Light/dark mode and the accent colour picker in the header.
// ======================================================================

// Dark by default (matches the landing page). The choice is remembered in this browser.
let savedTheme = null;
try {
    savedTheme = localStorage.getItem('basics-theme');
}
catch (e) { /* storage can be blocked */ }
rootEl.dataset.theme = savedTheme === 'light' ? 'light' : 'dark';
const drawThemeButtons = () => {
    $('[data-mode]').innerHTML = icon(rootEl.dataset.theme === 'dark' ? 'sun' : 'moon', 18);
    $('[data-acc]').innerHTML = icon('palette', 18);
};
drawThemeButtons();

const ACCENTS = {
    'Crimson': null, 'Deep purple': ['#341531', '#341531', '#f1e8f0', '#dcc7d9', '#6a2d65', '#dcaed6', '#2a1528', '#4d2548'], 'Pink': ['#d6336c', '#c2255c', '#fde8ef', '#f8c4d6', '#d6336c', '#f783ac', '#3a1826', '#5e2540'], 'Lime green': ['#4d7c0f', '#4d7c0f', '#ecfccb', '#d9f99d', '#65a30d', '#bef264', '#1f2a0c', '#3a4d14'], 'Navy blue': ['#1e3a8a', '#1e3a8a', '#e5ebfa', '#c3d0f4', '#3b5bdb', '#a5b8ff', '#131c3a', '#243a7a'], 'Butter yellow': ['#a16207', '#854d0e', '#fef9c3', '#fde68a', '#a16207', '#fde047', '#2e2606', '#54440a'], 'Teal': ['#0f766e', '#0f766e', '#d9f7f3', '#99e6dc', '#14917f', '#5eead4', '#0d2b28', '#14514b'], 'Orange': ['#c2410c', '#c2410c', '#ffedd5', '#fdba74', '#c2410c', '#fdba74', '#33190a', '#6b3512']
};

let accentName = 'Crimson';

const accentPalette = document.createElement('div');

accentPalette.id = 'pal';

accentPalette.hidden = true;

accentPalette.innerHTML = Object.keys(ACCENTS).map(n => `<button class='sw' data-pick='${n}' aria-label='${n}' title='${n}' style='background:${ACCENTS[n] ? ACCENTS[n][0] : '#8a1426'}'></button>`).join('');

document.body.appendChild(accentPalette);

const applyAccent = n => {
    accentName = n;
    const a = ACCENTS[n], d = rootEl.dataset.theme === 'dark', s = rootEl.style;
    ['--crt', '--cr', '--tint', '--tint2'].forEach((v, i) => a ? s.setProperty(v, a[d ? i + 4 : i]) : s.removeProperty(v));
    // Text on accent buttons: dark on the bright default rose, white on every other accent.
    s.setProperty('--onc', n === 'Crimson' && d ? '#1a0a0e' : '#fff');
    accentPalette.querySelectorAll('.sw').forEach(b => b.classList.toggle('on', b.dataset.pick === n));
};

applyAccent('Crimson');

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    if (t.closest('[data-mode]')) {
        rootEl.dataset.theme = rootEl.dataset.theme === 'dark' ? 'light' : 'dark';
        try {
            localStorage.setItem('basics-theme', rootEl.dataset.theme);
        }
        catch (x) { /* ignore */ }
        drawThemeButtons();
        applyAccent(accentName);
        if (typeof renderSidebar === 'function' && ME)
            renderSidebar();
    }
    if (t.closest('[data-acc]'))
        accentPalette.hidden = !accentPalette.hidden;
    else if (x = t.closest('[data-pick]')) {
        applyAccent(x.dataset.pick);
        accentPalette.hidden = true;
    }
    else if (!t.closest('#pal'))
        accentPalette.hidden = true;
});
