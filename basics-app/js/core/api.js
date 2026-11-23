// ======================================================================
// api.js
// Talking to the Basics server: one place for the address, the sign-in
// token and error handling.
// ======================================================================

// The sign-in lives in an HttpOnly cookie set by the server: scripts on the
// page can never read it, so an injected script cannot steal the session.
const apiBase = () => {
    const configured = (window.BASICS_CONFIG || {}).apiBase;
    if (configured)
        return configured.replace(/\/$/, '');
    if (location.protocol === 'file:')
        return 'http://127.0.0.1:8000';
    if (location.port === '8000' || location.pathname.startsWith('/app'))
        return '';
    return 'http://127.0.0.1:8000';
};

class ApiError extends Error {
    constructor(status, message) {
        super(message);
        this.status = status;
    }
}

// Set by session.js: called when the server says the sign-in is no longer valid,
// and when the person must choose a new password before doing anything else.
let onSessionExpired = () => { };
let onMustChangePassword = () => { };

async function apiFetch(path, { method = 'GET', body, form } = {}) {
    // The server refuses state-changing requests without this header (CSRF protection).
    const headers = { 'X-Requested-With': 'basics' };
    let payload;
    if (form) {
        payload = form;                       // the browser sets the multipart boundary
    }
    else if (body !== undefined) {
        headers['Content-Type'] = 'application/json';
        payload = JSON.stringify(body);
    }
    let res;
    try {
        res = await fetch(apiBase() + path, { method, headers, body: payload, credentials: 'include', cache: 'no-store' });
    }
    catch (e) {
        throw new ApiError(0, 'Cannot reach the Basics server. Check your connection and try again.');
    }
    let data = null;
    try {
        data = await res.json();
    }
    catch (e) { /* empty body */ }
    if (!res.ok) {
        let message = (data && data.detail) || res.statusText || 'Something went wrong.';
        if (Array.isArray(message))   // validation errors from the server
            message = message.map(m => (m.loc ? m.loc[m.loc.length - 1] + ': ' : '') + m.msg).join('. ');
        if (res.status === 401 && !path.startsWith('/api/auth/'))
            onSessionExpired(message);
        if (res.status === 403 && /new password first/i.test(String(message)))
            onMustChangePassword();
        throw new ApiError(res.status, String(message));
    }
    return data;
}

const api = {
    get: p => apiFetch(p),
    post: (p, body) => apiFetch(p, { method: 'POST', body: body === undefined ? {} : body }),
    put: (p, body) => apiFetch(p, { method: 'PUT', body }),
    del: p => apiFetch(p, { method: 'DELETE' }),
    upload: (p, form) => apiFetch(p, { method: 'POST', form })
};

// Run a server action: shows a message if it fails and returns null instead of throwing.
async function attempt(fn, { success } = {}) {
    try {
        const result = await fn();
        if (success)
            toast(success);
        return result === undefined ? true : result;
    }
    catch (e) {
        toast(e.message || 'Something went wrong.');
        return null;
    }
}
