// ======================================================================
// common-actions.js
// Behaviour shared by every page: vibration on tap, [data-toast] buttons, and the "(sample)" message for buttons that are not wired up yet.
// ======================================================================

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    const b = t.closest('button');
    if (b && !b.disabled)
        vibrate(b.classList.contains('cta') || b.classList.contains('p') ? [12, 40, 12] : 8);
    if (x = t.closest('[data-toast]'))
        toast(x.dataset.toast);
    if (b && !b.disabled && !Object.keys(b.dataset).length && !b.id && !b.closest('#land')) {
        if (b.closest('.chips'))
            b.classList.toggle('on2');
        else
            toast((b.textContent.trim() || 'Action') + ': done (sample)');
    }
});
