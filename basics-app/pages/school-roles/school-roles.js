// ======================================================================
// school-roles.js
// The school names its own roles (Bursar, Head of Admin, Store Keeper...)
// and decides, module by module, whether each role can view, edit or
// approve. Templates give a starting point; nothing about a role's name
// changes what it can do.
// ======================================================================

pages.sroles = () => {
    const roles = load('roles', '/api/school/roles', 'sroles');
    const meta = load('roletpl', '/api/school/roles/templates', 'sroles');
    const head = pageHeader('Roles', 'Name roles the way your school does, then choose what each can do.', `<button class='btn p' data-rnew>${icon('plus', 16)} New role</button>`);
    if (!roles || !meta) return loading('Roles');
    if (roles.error) return failed('Roles', roles);
    return head + (roles.length ? `<div class='srole-key sub'>What each can do: <span class='srm l1'>View</span><span class='srm l2'>Edit</span><span class='srm l3'>Approve</span></div><div class='sroles'>${roles.map(r => `<button class='card srole' data-redit='${r.id}'><div class='row' style='justify-content:space-between'><b>${E(r.name)}</b><span class='sub'>${r.holders} ${r.holders === 1 ? 'person' : 'people'}</span></div>${r.description ? `<p class='sub'>${E(r.description)}</p>` : ''}<div class='srole-m'>${Object.entries(r.permissions).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, v]) => `<span class='srm l${v}'>${E((meta.modules.find(m => m.key === k) || {}).label || k)}</span>`).join('')}${Object.keys(r.permissions).length > 8 ? `<span class='sub'>+${Object.keys(r.permissions).length - 8} more</span>` : ''}</div></button>`).join('')}</div>`
        : `<div class='card sempty'>No roles yet. Start from a template such as ${UNI() ? 'Registrar, Dean of Faculty or Head of Department' : 'Bursar, Principal or Store Manager'}, then rename it and adjust what it can do.<div style='margin-top:14px'><button class='btn p' data-rnew>Create the first role</button></div></div>`);
};

function roleForm(r) {
    const meta = SC.roletpl, perms = r ? r.permissions : {};
    const groups = {};
    meta.modules.forEach(m => (groups[m.group] = groups[m.group] || []).push(m));
    const lv = ['none', 'view', 'edit', 'approve'];
    return `<h2>${r ? 'Edit role' : 'New role'}</h2><p class='sub'>The name is yours to choose. What the role can do is set below.${UNI() ? ' Whether it covers a faculty, a department or the whole university is chosen per person on the Staff page.' : ''}</p>
<form class='sform' data-rsaverole='${r ? r.id : ''}'><div class='sgrid'>${fieldHtml({ key: 'name', label: 'Role name', required: true }, r ? r.name : '')}
${r ? '' : `<label class='fl'>Start from<select name='template' data-rtpl><option value=''>Blank</option>${Object.keys(meta.templates).map(t => `<option>${E(t)}</option>`).join('')}</select></label>`}
${fieldHtml({ key: 'description', label: 'Description', type: 'longtext' }, r ? r.description : '')}</div>
<div class='spm'>${Object.entries(groups).map(([g, mods]) => `<div class='spm-g'><b class='sub'>${E(g)}</b>${mods.map(m => `<div class='spm-r'><span><b>${E(m.label)}</b>${m.sensitive ? ' ' + pill('Private', 'wait') : ''}<span class='sub'>${E(m.description)}</span></span><span class='spm-lv' role='radiogroup' aria-label='${E(m.label)}'>${lv.map((l, i) => `<label><input type='radio' name='p-${m.key}' value='${i}' ${(perms[m.key] || 0) === i ? 'checked' : ''}><span>${l}</span></label>`).join('')}</span></div>`).join('')}</div>`).join('')}</div>
<div class='sform-foot'><button class='btn p' type='submit'>${r ? 'Save role' : 'Create role'}</button>${r ? `<button class='btn danger' type='button' data-rdelrole='${r.id}'>Delete role</button>` : ''}</div></form>`;
}

document.addEventListener('click', async e => {
    const t = e.target;
    let x;
    if (t.closest('[data-rnew]') || (x = t.closest('[data-redit]'))) {
        if (!SC.roletpl) SC.roletpl = await attempt(() => api.get('/api/school/roles/templates'));
        if (SC.roletpl) openModal(roleForm(x ? (SC.roles || []).find(r => r.id === x.dataset.redit) : null), true);
        return;
    }
    if (x = t.closest('[data-rdelrole]')) {
        if (confirm('Delete this role? Everyone who holds it loses what it allowed.') && await attempt(() => api.del('/api/school/roles/' + x.dataset.rdelrole), { success: 'Role deleted' })) {
            closeModal();
            drop('roles', 'staff');
            redrawSchool('sroles');
        }
    }
});

document.addEventListener('change', e => {
    if (!e.target.matches('[data-rtpl]')) return;
    const perms = SC.roletpl.templates[e.target.value] || {}, form = e.target.closest('form');
    SC.roletpl.modules.forEach(m => { const el = form.querySelector(`[name='p-${m.key}'][value='${perms[m.key] || 0}']`); if (el) el.checked = true; });
    const name = form.querySelector("[name='name']");
    if (!name.value && e.target.value) name.value = e.target.value;
});

document.addEventListener('submit', async e => {
    const f = e.target.closest('[data-rsaverole]');
    if (!f) return;
    e.preventDefault();
    const v = formValues(f), id = f.dataset.rsaverole, permissions = {};
    SC.roletpl.modules.forEach(m => { const c = f.querySelector(`[name='p-${m.key}']:checked`); if (c && +c.value) permissions[m.key] = +c.value; });
    const body = { name: v.name, description: v.description, template: v.template || '', permissions };
    if (await attempt(() => id ? api.put('/api/school/roles/' + id, body) : api.post('/api/school/roles', body), { success: 'Role saved' })) {
        closeModal();
        drop('roles');
        redrawSchool('sroles');
    }
});
