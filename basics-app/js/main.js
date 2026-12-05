// ======================================================================
// main.js
// Start-up: fills the landing/login screens, then either resumes a saved
// sign-in or waits for the person to sign in.
// ======================================================================

// Fill in the two full-screen overlays (their markup lives in their page files).
$('#land').innerHTML = renderLanding();
$('#login').innerHTML = renderLogin();
// Put the Basics logo in front of every wordmark, then start the landing page motion.
document.querySelectorAll('.logo').forEach(l => {
    if (!l.querySelector('.mk'))
        l.insertAdjacentHTML('afterbegin', brandMark());
});
startLanding();
// Header: back / forward button icons.
$('[data-hb]').innerHTML = icon('left', 22);
$('[data-hf]').innerHTML = icon('right', 22);
// Nothing is shown until someone is signed in, so keep the app shell empty.
showLoginStep(1);
// Opened from a password-reset email? Otherwise: already signed in on this browser? Go straight in.
if (!checkResetLink()) {
    resumeSession().then(ok => {
        if (!ok)
            $('#login').style.display = 'flex';
    });
}
