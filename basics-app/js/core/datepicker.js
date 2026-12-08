// ======================================================================
// datepicker.js
// Every <input type="date"> in the app becomes a button showing the date in
// words ("8 Dec 2026") that opens the app's own calendar, instead of the
// browser's picker. The original input stays in the form (as a hidden input
// with the same name and data attributes), so forms and change handlers
// work as before; it still holds the date as YYYY-MM-DD.
// ======================================================================

const DP = { input: null, view: null, el: null };
const dpISO = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const dpParse = s => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return m ? new Date(+m[1], m[2] - 1, +m[3]) : null; };
const dpLabel = s => { const d = dpParse(s); return d ? d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : ''; };

function dpEnhance(input) {
    if (input.dataset.dpDone) return;
    input.dataset.dpDone = '1';
    if (input.required) input.dataset.dpRequired = '1';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'dp-btn' + (input.className ? ' ' + input.className : '');
    btn.disabled = input.disabled;
    btn.setAttribute('aria-haspopup', 'dialog');
    if (input.getAttribute('aria-label')) btn.setAttribute('aria-label', input.getAttribute('aria-label'));
    input.type = 'hidden';
    input.after(btn);
    dpPaint(input);
}

function dpPaint(input) {
    const btn = input.nextElementSibling;
    if (!btn || !btn.classList.contains('dp-btn')) return;
    const text = dpLabel(input.value);
    btn.innerHTML = `${icon('cal', 16)}<span class='${text ? '' : 'dp-ph'}'>${text || 'Choose a date'}</span>`;
}

function dpOpen(input) {
    dpClose();
    DP.input = input;
    input.nextElementSibling.setAttribute('aria-expanded', 'true');
    const d = dpParse(input.value) || new Date();
    DP.view = new Date(d.getFullYear(), d.getMonth(), 1);
    DP.el = document.createElement('div');
    DP.el.className = 'dp';
    DP.el.setAttribute('role', 'dialog');
    DP.el.setAttribute('aria-label', 'Choose a date');
    document.body.appendChild(DP.el);
    dpDraw();
    dpPlace();
    const focus = DP.el.querySelector('.dp-d.on') || DP.el.querySelector('.dp-d.today') || DP.el.querySelector('.dp-d');
    if (focus) focus.focus();
}

function dpPlace() {
    if (!DP.el || !DP.input) return;
    const r = DP.input.nextElementSibling.getBoundingClientRect(), h = DP.el.offsetHeight, w = DP.el.offsetWidth;
    const below = innerHeight - r.bottom > h + 12;
    DP.el.style.top = Math.max(8, below ? r.bottom + 6 : r.top - h - 6) + 'px';
    DP.el.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px';
}

function dpDraw() {
    const v = DP.view, sel = DP.input.value, today = dpISO(new Date());
    const min = DP.input.getAttribute('min') || '', max = DP.input.getAttribute('max') || '';
    const first = (new Date(v.getFullYear(), v.getMonth(), 1).getDay() + 6) % 7;   // Monday first
    const days = new Date(v.getFullYear(), v.getMonth() + 1, 0).getDate();
    const cells = [];
    for (let i = 0; i < first; i++) cells.push(`<span></span>`);
    for (let n = 1; n <= days; n++) {
        const iso = dpISO(new Date(v.getFullYear(), v.getMonth(), n)), off = (min && iso < min) || (max && iso > max);
        cells.push(`<button type='button' class='dp-d${iso === sel ? ' on' : ''}${iso === today ? ' today' : ''}' data-dpday='${iso}'${off ? ' disabled' : ''} aria-label='${dpLabel(iso)}'${iso === sel ? " aria-pressed='true'" : ''}>${n}</button>`);
    }
    const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    DP.el.innerHTML = `<div class='dp-h'><button type='button' class='dp-nav' data-dpmove='-1' aria-label='Previous month'>${icon('left', 16)}</button>
<span class='dp-t'><select data-dpmonth aria-label='Month'>${months.map((m, i) => `<option value='${i}'${i === v.getMonth() ? ' selected' : ''}>${m}</option>`).join('')}</select><input data-dpyear type='number' value='${v.getFullYear()}' aria-label='Year'></span>
<button type='button' class='dp-nav' data-dpmove='1' aria-label='Next month'>${icon('right', 16)}</button></div>
<div class='dp-w'>${['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map(x => `<span>${x}</span>`).join('')}</div>
<div class='dp-g'>${cells.join('')}</div>
<div class='dp-f'><button type='button' class='btn sm' data-dpday='${today}'>Today</button>${sel && !DP.input.dataset.dpRequired ? `<button type='button' class='btn sm' data-dpday=''>Clear</button>` : ''}</div>`;
}

function dpPick(iso) {
    const input = DP.input;
    dpClose();
    if (input.value === iso) return;
    input.value = iso;
    dpPaint(input);
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
    input.nextElementSibling.focus();
}

function dpClose() {
    if (DP.input && DP.input.nextElementSibling) DP.input.nextElementSibling.setAttribute('aria-expanded', 'false');
    if (DP.el) DP.el.remove();
    DP.el = null;
    DP.input = null;
}

// Turn date inputs into pickers as pages and pop-ups are drawn.
new MutationObserver(() => document.querySelectorAll('input[type=date]').forEach(dpEnhance))
    .observe(document.documentElement, { childList: true, subtree: true });

// A page that sets a date input's value later (e.g. "today" on a register) is repainted too.
const dpDesc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
Object.defineProperty(HTMLInputElement.prototype, 'value', {
    get() { return dpDesc.get.call(this); },
    set(v) { dpDesc.set.call(this, v); if (this.dataset && this.dataset.dpDone) dpPaint(this); },
    configurable: true
});

document.addEventListener('click', e => {
    const btn = e.target.closest('.dp-btn');
    if (btn) {
        const input = btn.previousElementSibling;
        if (DP.input === input) dpClose(); else dpOpen(input);
        e.preventDefault();
        return;
    }
    if (!DP.el) return;
    if (!e.target.closest('.dp')) { dpClose(); return; }
    const day = e.target.closest('[data-dpday]');
    if (day) { dpPick(day.dataset.dpday); return; }
    const move = e.target.closest('[data-dpmove]');
    if (move) { DP.view = new Date(DP.view.getFullYear(), DP.view.getMonth() + +move.dataset.dpmove, 1); dpDraw(); dpPlace(); }
}, true);

document.addEventListener('change', e => {
    if (!DP.el || !e.target.closest('.dp')) return;
    if (e.target.matches('[data-dpmonth]')) DP.view = new Date(DP.view.getFullYear(), +e.target.value, 1);
    if (e.target.matches('[data-dpyear]') && /^\d{4}$/.test(e.target.value)) DP.view = new Date(+e.target.value, DP.view.getMonth(), 1);
    e.stopPropagation();
    dpDraw();
    dpPlace();
}, true);

document.addEventListener('keydown', e => {
    if (!DP.el) return;
    if (e.key === 'Escape') { const b = DP.input.nextElementSibling; dpClose(); b.focus(); e.stopPropagation(); e.preventDefault(); return; }
    const day = e.target.closest('.dp-d');
    if (!day) return;
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    if (!step) return;
    e.preventDefault();
    const d = dpParse(day.dataset.dpday);
    d.setDate(d.getDate() + step);
    const iso = dpISO(d);
    if (d.getMonth() !== DP.view.getMonth()) { DP.view = new Date(d.getFullYear(), d.getMonth(), 1); dpDraw(); dpPlace(); }
    const next = DP.el.querySelector(`[data-dpday='${iso}']`);
    if (next) next.focus();
}, true);

addEventListener('resize', dpPlace);
addEventListener('scroll', dpPlace, true);

// The hidden input can't use the browser's "required" check, so do it here.
document.addEventListener('submit', e => {
    const missing = [...e.target.querySelectorAll('input[data-dp-required]')].find(i => !i.value);
    if (!missing) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const btn = missing.nextElementSibling;
    btn.classList.add('dp-bad');
    btn.focus();
    toast('Choose a date first.');
}, true);
