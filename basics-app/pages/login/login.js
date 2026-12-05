// ======================================================================
// login.js
// Login screens: choose account type, sign in (or sign up as a rogue
// learner), enter the emailed verification code.
// ======================================================================

// Held in memory only, so "Send a new code" can repeat the sign-in. Cleared after sign-in.
let loginState = { mode: 'signin', challenge: null, email: '', password: '', name: '' };

function renderLogin() {
    return `<div class='lg2' id='ls1'><span class='logo'>Basics by Diurnal</span><h2 style='margin:0'>Who is signing in?</h2><p class='sub' style='margin:0'>Choose your account type to continue.</p><div class='acc'><button class='ac' data-acct='student'><b>Student</b><span>Submit work, study your Basics and track your mastery.</span></button><button class='ac' data-acct='instructor'><b>Instructor</b><span>Set marking rules, review submissions and see class gaps.</span></button><button class='ac' data-acct='admin'><b>Admin</b><span>Manage users, courses and school settings.</span></button><button class='ac' data-acct='staff'><b>Staff</b><span>Bursary, HR, records, store and the rest of the school office.</span></button><button class='ac' data-acct='parent'><b>Parent</b><span>Pay fees, follow attendance and read report cards.</span></button><button class='ac' data-acct='rogue'><b>Rogue learner</b><span>Learn on your own with your notes and uploads. No school needed.</span></button></div></div>
<div class='card lg' id='ls2' style='display:none'><button class='btn' data-lback style='justify-self:start'>‹ Back</button><h2><span id='lmode'>Sign in</span> as <span id='lt'>Student</span></h2><input type='hidden' id='lr' value='student'><label id='lname-wrap' style='display:none'>Your name<input id='lname' autocomplete='name' maxlength='80'></label><label>Email<input id='lemail' type='email' autocomplete='username' maxlength='254'></label><label>Password<input id='lpass' type='password' autocomplete='current-password' maxlength='200'></label><p class='err' id='lerr' role='alert'></p><button class='cta' data-vf>Continue</button><button class='btn' data-forgot style='justify-self:start;padding:2px 8px' id='lforgot'>Forgot your password?</button><p class='sub' style='margin:0' id='lnote'>School accounts are created by your school administrator.</p><p class='sub' style='margin:0;display:none' id='lswitch'><span id='lswitch-text'>New here?</span> <button class='btn' style='padding:2px 8px' data-lswitch>Create an account</button></p></div>
<div class='card lg' id='ls3' style='display:none'><button class='btn' data-lb3 style='justify-self:start'>‹ Back</button><h2>We emailed you a code</h2><p class='sub' style='margin:0'>Enter the 5-digit code sent to <b id='lhint'></b>.</p><p class='sub' id='ldev' style='margin:0;display:none'></p><input class='ci' id='vc' maxlength='5' inputmode='numeric' autocomplete='one-time-code' placeholder='• • • • •' aria-label='Verification code' style='text-align:center;letter-spacing:8px;font-size:20px'><p class='err' id='verr' role='alert'></p><button class='cta' data-login>Verify</button><label style='display:flex;gap:8px;align-items:center;font-size:14px'><input type='checkbox' id='vremember' checked style='width:auto'> Remember this device for 30 days</label><p class='sub' style='margin:0'>Did not get a code? <button class='btn' style='padding:2px 8px' data-resend>Send a new code</button></p></div>
<div class='card lg' id='ls4' style='display:none'><button class='btn' data-lb4 style='justify-self:start'>‹ Back</button><h2>Forgot your password?</h2><p class='sub' style='margin:0'>Enter your email. If it belongs to an account, we will email you a link to choose a new password.</p><label>Email<input id='femail' type='email' autocomplete='username' maxlength='254'></label><p class='err' id='ferr' role='alert'></p><p class='sub' id='fdone' style='margin:0;display:none'></p><button class='cta' data-fsend>Email me a link</button></div>
<div class='card lg' id='ls5' style='display:none'><h2>Choose a new password</h2><p class='sub' style='margin:0'>At least 8 characters. Avoid common passwords and your name.</p><label>New password<input id='rpass' type='password' autocomplete='new-password' maxlength='200'></label><label>Type it again<input id='rpass2' type='password' autocomplete='new-password' maxlength='200'></label><p class='err' id='rerr' role='alert'></p><button class='cta' data-rsave>Save new password</button></div>
<div class='card lg' id='ls6' style='display:none'><h2>Choose your own password</h2><p class='sub' style='margin:0'>Your account was given a temporary password. Choose a new one to continue.</p><label>Temporary password<input id='mold' type='password' autocomplete='current-password' maxlength='200'></label><label>New password<input id='mnew' type='password' autocomplete='new-password' maxlength='200'></label><p class='err' id='merr' role='alert'></p><button class='cta' data-msave>Save and continue</button><button class='btn' data-out style='justify-self:start'>Sign out</button></div>`;
}

// Show one of the three steps (1 = account type, 2 = details, 3 = code).
function showLoginStep(n) {
    ['ls1', 'ls2', 'ls3', 'ls4', 'ls5', 'ls6'].forEach((id, i) => {
        const el = $('#' + id);
        if (el)
            el.style.display = i + 1 === n ? 'grid' : 'none';
    });
    if (n === 1) {
        loginState = { mode: 'signin', challenge: null, email: '', password: '', name: '' };
        ['#lemail', '#lpass', '#lname', '#vc'].forEach(s => { if ($(s)) $(s).value = ''; });
        setLoginMode('signin');
    }
}

// Sign in, or (rogue learners only) create an account.
function setLoginMode(mode) {
    loginState.mode = mode;
    const rogue = $('#lr').value === 'rogue', up = mode === 'signup';
    $('#lmode').textContent = up ? 'Create an account' : 'Sign in';
    $('#lname-wrap').style.display = up ? 'grid' : 'none';
    $('#lswitch').style.display = rogue ? 'block' : 'none';
    $('#lnote').style.display = rogue ? 'none' : 'block';
    $('#lswitch-text').textContent = up ? 'Already have an account?' : 'New here?';
    document.querySelector('[data-lswitch]').textContent = up ? 'Sign in' : 'Create an account';
    $('#lpass').autocomplete = up ? 'new-password' : 'current-password';
    $('#lforgot').style.display = up ? 'none' : 'inline-block';
    $('#lerr').textContent = '';
}

const setBusy = (btn, busy, label) => {
    if (!btn)
        return;
    btn.disabled = busy;
    if (busy) {
        btn.dataset.label = btn.textContent;
        btn.textContent = 'Please wait…';
    }
    else if (btn.dataset.label) {
        btn.textContent = label || btn.dataset.label;
    }
};

// The server answered step 1: either a session, or a code to enter.
async function afterCredentials(result) {
    if (result.signed_in) {
        loginState.password = '';
        await startSession();
        return;
    }
    loginState.challenge = result.challenge_id;
    $('#lhint').textContent = result.email_hint || loginState.email;
    $('#verr').textContent = '';
    $('#vc').value = '';
    const dev = $('#ldev');
    if (result.dev_code) {
        dev.style.display = 'block';
        dev.innerHTML = `Developer mode: your code is <b>${E(result.dev_code)}</b>`;
        $('#vc').value = result.dev_code;
    }
    else {
        dev.style.display = 'none';
    }
    showLoginStep(3);
    $('#vc').focus();
}

async function submitCredentials() {
    const btn = document.querySelector('[data-vf]'), err = $('#lerr');
    const email = $('#lemail').value.trim(), password = $('#lpass').value, name = $('#lname').value.trim();
    err.textContent = '';
    if (!email || !password || (loginState.mode === 'signup' && !name)) {
        err.textContent = 'Fill in every box.';
        return;
    }
    setBusy(btn, true);
    try {
        loginState.email = email;
        loginState.password = password;
        const result = loginState.mode === 'signup'
            ? await api.post('/api/auth/signup', { name, email, password })
            : await api.post('/api/auth/login', { email, password, account_type: $('#lr').value });
        await afterCredentials(result);
    }
    catch (e) {
        err.textContent = e.message;
    }
    finally {
        setBusy(btn, false);
    }
}

async function submitCode() {
    const btn = document.querySelector('[data-login]'), err = $('#verr');
    err.textContent = '';
    const code = $('#vc').value.trim();
    if (code.length < 5) {
        err.textContent = 'Enter the 5-digit code.';
        return;
    }
    setBusy(btn, true);
    try {
        await api.post('/api/auth/verify', { challenge_id: loginState.challenge, code, remember_device: $('#vremember').checked });
        loginState.password = '';
        await startSession();
    }
    catch (e) {
        err.textContent = e.message;
    }
    finally {
        setBusy(btn, false);
    }
}

// ---------------------------------------------------------------- forgotten password
let resetToken = null;

async function sendResetLink() {
    const btn = document.querySelector('[data-fsend]'), err = $('#ferr'), email = $('#femail').value.trim();
    err.textContent = '';
    if (!email) {
        err.textContent = 'Enter your email.';
        return;
    }
    setBusy(btn, true);
    try {
        const r = await api.post('/api/auth/forgot', { email });
        $('#fdone').textContent = r.message;
        $('#fdone').style.display = 'block';
        if (r.dev_link)
            $('#fdone').textContent += ' (Developer mode: the link is in the server log.)';
    }
    catch (e) {
        err.textContent = e.message;
    }
    finally {
        setBusy(btn, false);
    }
}

async function saveResetPassword() {
    const btn = document.querySelector('[data-rsave]'), err = $('#rerr');
    const a = $('#rpass').value, b = $('#rpass2').value;
    err.textContent = '';
    if (!a || a !== b) {
        err.textContent = a ? 'The two passwords are not the same.' : 'Type a new password.';
        return;
    }
    setBusy(btn, true);
    try {
        await api.post('/api/auth/reset', { token: resetToken, new_password: a });
        resetToken = null;
        toast('Password saved. Sign in with your new password.');
        showLoginStep(1);
    }
    catch (e) {
        err.textContent = e.message;
    }
    finally {
        setBusy(btn, false);
    }
}

async function saveOwnPassword() {
    const btn = document.querySelector('[data-msave]'), err = $('#merr');
    const o = $('#mold').value, n = $('#mnew').value;
    err.textContent = '';
    if (!o || !n) {
        err.textContent = 'Fill in both boxes.';
        return;
    }
    setBusy(btn, true);
    try {
        await api.post('/api/auth/change-password', { old_password: o, new_password: n });
        $('#mold').value = $('#mnew').value = '';
        await startSession();
        toast('Password saved.');
    }
    catch (e) {
        err.textContent = e.message;
    }
    finally {
        setBusy(btn, false);
    }
}

// Opened from the emailed link: #reset=<token>. The token is removed from the
// address bar straight away so it does not stay in the browser history.
function checkResetLink() {
    const m = /^#reset=([A-Za-z0-9_-]{10,200})$/.exec(location.hash || '');
    if (!m)
        return false;
    resetToken = m[1];
    history.replaceState(null, '', location.pathname + location.search);
    $('#login').style.display = 'flex';
    $('#land').style.display = 'none';
    showLoginStep(5);
    return true;
}

document.addEventListener('click', e => {
    const t = e.target;
    let x;
    if (t.closest('[data-forgot]')) {
        $('#femail').value = $('#lemail').value;
        $('#fdone').style.display = 'none';
        showLoginStep(4);
        return;
    }
    if (t.closest('[data-lb4]')) {
        showLoginStep(2);
        return;
    }
    if (t.closest('[data-fsend]')) {
        sendResetLink();
        return;
    }
    if (t.closest('[data-rsave]')) {
        saveResetPassword();
        return;
    }
    if (t.closest('[data-msave]')) {
        saveOwnPassword();
        return;
    }
    if (x = t.closest('[data-acct]')) {
        $('#lr').value = x.dataset.acct;
        $('#lt').textContent = ROLE_LABELS[x.dataset.acct];
        setLoginMode('signin');
        showLoginStep(2);
        $('#lemail').focus();
        return;
    }
    if (t.closest('[data-lback]')) {
        showLoginStep(1);
        return;
    }
    if (t.closest('[data-lb3]')) {
        showLoginStep(2);
        return;
    }
    if (t.closest('[data-lswitch]')) {
        setLoginMode(loginState.mode === 'signin' ? 'signup' : 'signin');
        return;
    }
    if (t.closest('[data-vf]')) {
        submitCredentials();
        return;
    }
    if (t.closest('[data-login]')) {
        submitCode();
        return;
    }
    if (t.closest('[data-resend]')) {
        if (loginState.email && loginState.password) {
            submitCredentials();
            toast('A new code is on its way');
        }
        else {
            showLoginStep(2);
        }
        return;
    }
    if (t.closest('[data-out]'))
        signOut();
});

// Enter submits whichever step is showing.
document.addEventListener('keydown', e => {
    if (e.key !== 'Enter' || !e.target.closest('#login'))
        return;
    if (e.target.closest('#ls2'))
        submitCredentials();
    else if (e.target.closest('#ls3'))
        submitCode();
    else if (e.target.closest('#ls4'))
        sendResetLink();
    else if (e.target.closest('#ls5'))
        saveResetPassword();
    else if (e.target.closest('#ls6'))
        saveOwnPassword();
});
