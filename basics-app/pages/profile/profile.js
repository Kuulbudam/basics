// ======================================================================
// profile.js
// Profile page (all account types): who you are, your numbers, and your
// password.
// ======================================================================

pages.profile = () => {
    const learner = currentRole === 'student' || currentRole === 'rogue', org = ME.organization ? ME.organization.name : 'No school (independent)';
    const detail = [['Account type', `<span class='b'>${E(ME.role_label)}</span>`], ['Email', E(ME.email)], ['School', E(org)], ME.level ? ['Level', E(ME.level)] : null, ME.department ? ['Department', E(ME.department)] : null, ME.matric ? ['Matric number', E(ME.matric)] : null].filter(Boolean);
    return `<div class='two2'><div class='stack'><div class='card' style='text-align:center'><div class='big' style='width:72px;height:72px;line-height:72px;border-radius:50%;background:var(--tint);margin:0 auto'>${E(initialsOf(ME.name).charAt(0))}</div><h2 style='margin:10px 0 0'>${E(ME.name)}</h2><p class='sub'>${E(ME.role_label)}${ME.level ? ', ' + E(ME.level) + ' level' : ''}${ME.department ? ', ' + E(ME.department) : ''}</p>${learner ? `<div class='grid' style='grid-template-columns:repeat(3,1fr)'><div><div class='big' style='font-size:20px'>${DASH.streak_days || 0}</div><div class='sub'>Day streak</div></div><div><div class='big' style='font-size:20px'>${DASH.concepts_mastered || 0}</div><div class='sub'>Concepts mastered</div></div><div><div class='big' style='font-size:20px'>${DASH.units_started || 0}</div><div class='sub'>Concepts started</div></div></div>` : ''}</div><div class='card'><b>Account</b>${detail.map(d => `<div class='li'><span>${d[0]}</span><span>${d[1]}</span></div>`).join('')}</div></div>
<div class='stack'><div class='card'><b>Change password</b><label class='fl'>Current password<input type='password' id='pw-old' autocomplete='current-password'></label><label class='fl'>New password<input type='password' id='pw-new' autocomplete='new-password'></label><p class='err' id='pw-err'></p><button class='btn p' data-pw>Change password</button><p class='sub'>Changing your password signs you out on your other devices.</p></div><div class='card'><b>Session</b><button class='btn' data-out style='margin-top:10px'>Log out</button></div></div></div>`;
};

document.addEventListener('click', async e => {
    if (!e.target.closest('[data-pw]'))
        return;
    const o = $('#pw-old').value, n = $('#pw-new').value;
    $('#pw-err').textContent = '';
    if (!o || !n) {
        $('#pw-err').textContent = 'Fill in both boxes.';
        return;
    }
    try {
        await api.post('/api/auth/change-password', { old_password: o, new_password: n });
        $('#pw-old').value = $('#pw-new').value = '';
        toast('Password changed. Your other devices were signed out.');
    }
    catch (err) {
        $('#pw-err').textContent = err.message;
    }
});
