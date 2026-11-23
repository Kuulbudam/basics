// ======================================================================
// utils.js
// Small helper functions used everywhere (query selector, HTML escaping, toast message, dates, CSV copy).
// ======================================================================

const $ = s => document.querySelector(s);

// Everything that comes from the server or from a user goes through this before it is put in a page.
const escapeHtml = s => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');

const E = escapeHtml;

const vibrate = n => {
    try {
        navigator.vibrate && navigator.vibrate(n);
    }
    catch (e) {
    }
};

const toast = m => {
    let t = $('#toast');
    if (!t) {
        t = document.createElement('div');
        t.id = 'toast';
        t.setAttribute('role', 'status');
        document.body.appendChild(t);
    }
    t.textContent = m;
    t.className = 'show';
    vibrate([8, 30, 8]);
    clearTimeout(toast.h);
    toast.h = setTimeout(() => {
        t.className = '';
    }, 2200);
};

const formatDate = d => d.toLocaleDateString('en-GB', {
    weekday: 'short', day: 'numeric', month: 'short'
});

const isoDate = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');

const average = (a, f) => Math.round(a.reduce((s, x) => s + f(x), 0) / (a.length || 1));

const copyCsvToClipboard = rows => {
    const t = rows.map(r => r.map(c => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\n');
    (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(() => toast('CSV copied to clipboard'), () => toast('Copy is blocked in this preview'));
};
