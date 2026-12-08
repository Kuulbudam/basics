// ======================================================================
// dropdown.js
// Custom dropdown menus. Every <select> on the page is automatically replaced by a nicer, keyboard-friendly dropdown.
// ======================================================================

const dropdownPopup = document.createElement('div');

dropdownPopup.id = 'ddp';

dropdownPopup.hidden = true;

dropdownPopup.tabIndex = -1;

document.body.appendChild(dropdownPopup);

let openSelect = null, activeOption = 0;

const selectLabel = s => {
    const l = s.closest('label');
    const named = l && l.querySelector('.fl-l');
    const text = named ? [...named.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim()
        : l ? [...l.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim() : '';
    return s.getAttribute('aria-label') || text || 'Options';
};

const triggerHtml = s => {
    const o = [...s.selectedOptions];
    if (s.multiple)
        return o.length ? o.slice(0, 2).map(x => `<span class='tag'>${escapeHtml(x.text)}</span>`).join('') + (o.length > 2 ? `<span class='tag'>+${o.length - 2}</span>` : '') : `<span class='ph'>${escapeHtml(s.dataset.ph || 'Select')}</span>`;
    const x = o[0];
    return x && x.value !== '' ? `<span>${escapeHtml(x.text)}</span>` : `<span class='ph'>${escapeHtml(x ? x.text : 'Select')}</span>`;
};

const enhanceSelect = s => {
    if (s.dataset.dd)
        return;
    s.dataset.dd = 1;
    const w = document.createElement('div'), b = document.createElement('button');
    w.className = 'dd';
    if (s.style.maxWidth)
        w.style.maxWidth = s.style.maxWidth;
    if (s.style.flex)
        w.style.flex = s.style.flex;
    b.type = 'button';
    b.className = 'dd-t';
    b.dataset.dd2 = 1;
    b.setAttribute('aria-haspopup', 'listbox');
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('aria-label', selectLabel(s));
    s.parentNode.insertBefore(w, s);
    w.append(b, s);
    s.tabIndex = -1;
    s.setAttribute('aria-hidden', 'true');
    s._r = () => {
        b.innerHTML = `<span class='v'>${triggerHtml(s)}</span>${icon('chev', 16)}`;
    };
    s._r();
    if (s.disabled)
        b.disabled = true;
};

const optionListHtml = s => [...s.options].map((o, i) => `<div class='dd-o' role='option' data-i='${i}' aria-selected='${o.selected}'${o.disabled ? " aria-disabled='true'" : ''}>${s.multiple ? `<span class='ck'>${o.selected ? icon('check', 12) : ''}</span>` : ''}<span style='flex:1'>${escapeHtml(o.text)}</span>${!s.multiple && o.selected ? icon('check', 16) : ''}</div>`).join('');

const visibleOptions = () => [...dropdownPopup.querySelectorAll('.dd-o')].filter(o => o.style.display !== 'none' && o.getAttribute('aria-disabled') !== 'true');

const markActiveOption = () => {
    dropdownPopup.querySelectorAll('.dd-o').forEach(o => o.classList.toggle('act', +o.dataset.i === activeOption));
    const a = dropdownPopup.querySelector('.dd-o.act');
    if (a)
        a.scrollIntoView({ block: 'nearest' });
};

const placePopup = b => {
    const r = b.getBoundingClientRect(), w = Math.max(r.width, 180);
    dropdownPopup.style.width = w + 'px';
    dropdownPopup.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
    dropdownPopup.style.top = r.bottom + 6 + 'px';
    const h = dropdownPopup.offsetHeight;
    if (r.bottom + 6 + h > innerHeight - 8 && r.top > innerHeight - r.bottom)
        dropdownPopup.style.top = Math.max(8, r.top - 6 - h) + 'px';
};

const openDropdown = b => {
    const s = b.parentNode.querySelector('select');
    if (!s || s.disabled)
        return;
    document.querySelectorAll('.dd-t[aria-expanded=true]').forEach(x => x.setAttribute('aria-expanded', 'false'));
    openSelect = s;
    dropdownPopup.className = s.multiple ? 'dd-m' : '';
    dropdownPopup.innerHTML = (s.options.length > 8 ? `<input class='dd-s' placeholder='Search' aria-label='Search options'>` : '') + `<div class='dd-l' role='listbox'${s.multiple ? " aria-multiselectable='true'" : ''}>${optionListHtml(s)}</div>` + (s.multiple ? `<div class='dd-f'><button class='btn' data-ddc>Clear</button><button class='btn p' data-ddd>Done</button></div>` : '');
    dropdownPopup.hidden = false;
    placePopup(b);
    b.setAttribute('aria-expanded', 'true');
    activeOption = Math.max([...s.options].findIndex(o => o.selected), 0);
    markActiveOption();
    (dropdownPopup.querySelector('.dd-s') || dropdownPopup).focus({ preventScroll: true });
};

const closeDropdown = f => {
    const b = openSelect && openSelect.parentNode.querySelector('.dd-t');
    dropdownPopup.hidden = true;
    document.querySelectorAll('.dd-t[aria-expanded=true]').forEach(x => x.setAttribute('aria-expanded', 'false'));
    openSelect = null;
    if (f && b && b.isConnected)
        b.focus();
};

const pickOption = i => {
    const s = openSelect, o = s && s.options[i];
    if (!o || o.disabled)
        return;
    vibrate(6);
    if (s.multiple) {
        o.selected = !o.selected;
        s.dispatchEvent(new Event('change', { bubbles: true }));
        if (!s.isConnected) {
            closeDropdown();
            return;
        }
        s._r();
        const l = dropdownPopup.querySelector('.dd-l'), y = l.scrollTop;
        l.innerHTML = optionListHtml(s);
        l.scrollTop = y;
        markActiveOption();
    }
    else {
        s.value = o.value;
        s._r();
        const b = s.parentNode.querySelector('.dd-t');
        closeDropdown();
        s.dispatchEvent(new Event('change', { bubbles: true }));
        if (b.isConnected)
            b.focus();
    }
};

document.addEventListener('click', e => {
    const t = e.target, b = t.closest('.dd-t'), o = t.closest('#ddp .dd-o');
    if (b) {
        if (!b.disabled) {
            if (openSelect && b.parentNode.contains(openSelect))
                closeDropdown();
            else
                openDropdown(b);
        }
        return;
    }
    if (o) {
        activeOption = +o.dataset.i;
        pickOption(activeOption);
        return;
    }
    if (t.closest('[data-ddc]')) {
        const s = openSelect;
        [...s.options].forEach(x => x.selected = false);
        s.dispatchEvent(new Event('change', { bubbles: true }));
        if (s.isConnected) {
            s._r();
            dropdownPopup.querySelector('.dd-l').innerHTML = optionListHtml(s);
            markActiveOption();
        }
        else
            closeDropdown();
        return;
    }
    if (t.closest('[data-ddd]')) {
        closeDropdown(true);
        return;
    }
    if (!dropdownPopup.hidden && !t.closest('#ddp'))
        closeDropdown();
});

document.addEventListener('keydown', e => {
    const k = e.key;
    if (!dropdownPopup.hidden) {
        const v = visibleOptions(), i = v.findIndex(o => +o.dataset.i === activeOption);
        if (k === 'Escape') {
            closeDropdown(true);
            e.preventDefault();
        }
        else if (k === 'ArrowDown' || k === 'ArrowUp') {
            const n = v[Math.min(Math.max(i + (k === 'ArrowDown' ? 1 : -1), 0), v.length - 1)];
            if (n) {
                activeOption = +n.dataset.i;
                markActiveOption();
            }
            e.preventDefault();
        }
        else if (k === 'Home' || k === 'End') {
            const n = v[k === 'Home' ? 0 : v.length - 1];
            if (n) {
                activeOption = +n.dataset.i;
                markActiveOption();
            }
            e.preventDefault();
        }
        else if (k === 'Enter' || (k === ' ' && !e.target.classList.contains('dd-s'))) {
            if (!e.target.closest('[data-ddc],[data-ddd]')) {
                pickOption(activeOption);
                e.preventDefault();
            }
        }
        else if (k === 'Tab')
            closeDropdown();
    }
    else if (k === 'ArrowDown' && e.target.closest && e.target.closest('.dd-t')) {
        openDropdown(e.target.closest('.dd-t'));
        e.preventDefault();
    }
});

document.addEventListener('input', e => {
    if (e.target.classList.contains('dd-s')) {
        const q = e.target.value.toLowerCase();
        dropdownPopup.querySelectorAll('.dd-o').forEach(o => {
            o.style.display = o.textContent.toLowerCase().includes(q) ? '' : 'none';
        });
        const v = visibleOptions();
        if (v[0]) {
            activeOption = +v[0].dataset.i;
            markActiveOption();
        }
    }
});

addEventListener('resize', () => {
    if (!dropdownPopup.hidden)
        closeDropdown();
});

document.addEventListener('scroll', e => {
    if (!dropdownPopup.hidden && !dropdownPopup.contains(e.target))
        closeDropdown();
}, true);

new MutationObserver(() => {
    document.querySelectorAll('select:not([data-dd])').forEach(s => {
        if (!s.closest('#ddp'))
            enhanceSelect(s);
    });
}).observe(document.body, { childList: true, subtree: true });

document.querySelectorAll('select:not([data-dd])').forEach(enhanceSelect);
