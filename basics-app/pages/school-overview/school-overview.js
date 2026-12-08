// ======================================================================
// school-overview.js
// The school at a glance for leadership and office staff: headline numbers,
// what is waiting for this person, students who may need attention, and a
// plain-language briefing written from the school's own figures.
// ======================================================================

pages.sdash = () => {
    const d = load('overview', '/api/school/overview', 'sdash');
    const title = `${greeting()}, ${E(greetName(ME.name))}`;
    if (!d) return loading(title, SCHOOL ? SCHOOL.name : '');
    if (d.error) return failed(title, d);
    const f = d.fees, att = d.attendance_today, brief = SC.briefing;
    const uni = d.institution === 'university';
    const kpis = [
        ['Students', d.counts.students, uni ? plural(d.counts.departments || 0, 'department') : plural(d.counts.classes, W('class'), W('class') + 'es')],
        ['Staff', d.counts.staff, uni ? plural(d.counts.courses || 0, 'course') + ' in the catalogue' : plural(d.counts.parents, 'parent account')],
        uni ? (d.results ? ['Registered', d.results.registered, 'students with approved courses'] : null)
            : att.marked ? ['Present today', att.rate + '%', `${att.absent} absent`] : ['Present today', '—', 'No registers marked yet'],
        f ? ['Fees collected', moneyShort(f.collected), `${pct(f.collected, f.expected)}% of ${moneyShort(f.expected)}`] : null,
    ].filter(Boolean);
    return pageHeader(title, `${SCHOOL ? E(SCHOOL.name) + ' · ' : ''}${d.term ? E(d.term) : `No ${W('term')} set up yet`}`) +
        (!d.term ? `<div class='card sov-start'><div><b>No ${W('term')} is running yet</b><p class='sub'>${uni ? 'Students can’t register courses, and fees, attendance and results have nowhere to go, until the current semester is started.' : 'Fees, attendance and results have nowhere to go until the current term is started.'}${ME.role === 'admin' ? '' : ' Ask an administrator to start it.'}</p></div>${ME.role === 'admin' ? `<button class='btn p' data-v='sset'>Start the ${W('term')}</button>` : ''}</div>` : '') +
        `<div class='kpis'>${kpis.map(k => `<div class='card kpi'><div class='sub'>${k[0]}</div><div class='big'>${k[1]}</div><div class='sub'>${k[2]}</div></div>`).join('')}</div>
<div class='sov'><div class='stack'>
${can('reports') ? `<div class='card sbrief'><div class='row' style='justify-content:space-between'><b>Weekly briefing</b>${brief && brief.ai ? pill('Written by AI from your figures', 'n') : ''}</div>${brief ? `<p class='sbrief-t'>${E(brief.text)}</p>` : `<p class='sub'>A short summary of fees, attendance, results and what needs a decision.</p>`}<button class='btn${brief ? '' : ' p'}' data-brief>${brief ? 'Write it again' : 'Write this week’s briefing'}</button></div>` : ''}
${f ? `<div class='card'><div class='row' style='justify-content:space-between'><b>Fees this ${W('term')}</b><button class='btn sm' data-v='sfees'>Open fees</button></div>
<div class='sfbar' role='img' aria-label='${pct(f.collected, f.expected)} percent collected'><i style='width:${pct(f.collected, f.expected)}%'></i></div>
<div class='sline'><span>Collected</span><b>${money(f.collected)}</b></div><div class='sline'><span>Outstanding</span><b>${money(f.outstanding)}</b></div><div class='sline'><span>Last 7 days</span><b>${money(f.this_week)}</b></div><div class='sline'><span>Families paid in full</span><b>${f.paid_in_full} of ${f.invoices}</b></div></div>` : ''}
${d.spending ? `<div class='card'><b>Spending</b><div class='sline'><span>Approved this month</span><b>${money(d.spending.approved_this_month)}</b></div><div class='sline'><span>Requests waiting</span><b>${d.spending.pending}</b></div></div>` : ''}
</div><div class='stack'>
<div class='card'><b>Waiting for you</b>${d.inbox.length ? d.inbox.map(i => `<button class='sinbox' data-v='${INBOX_PAGE[i.page] || i.page.replace(':', '-')}'><span class='sinbox-n'>${i.count}</span><span>${E(i.label)}</span>${icon('right', 16)}</button>`).join('') : `<p class='sub'>Nothing needs you right now.</p>`}</div>
${d.warnings.length ? `<div class='card'><b>Students who may need attention</b><p class='sub' style='margin:2px 0 8px'>For a person to review. Nothing has been sent to anyone.</p>${d.warnings.map(w => `<div class='swarn'><b>${E(w.name)}</b> <span class='sub'>${E(w.class_name)}</span><div class='sub'>${w.reasons.map(E).join(' · ')}</div></div>`).join('')}</div>` : ''}
${d.on_leave && d.on_leave.length ? `<div class='card'><b>On leave today</b><p class='sub'>${d.on_leave.map(E).join(', ')}</p></div>` : ''}
${d.results && uni ? `<div class='card'><div class='row' style='justify-content:space-between'><b>Results this semester</b><button class='btn sm' data-v='sres'>Open results</button></div><div class='sline'><span>Course sheets released by Senate</span><b>${d.results.released}</b></div><div class='sline'><span>In approval (HoD, Dean, Senate)</span><b>${d.results.in_approval}</b></div></div>` : ''}
${d.results && !uni ? `<div class='card'><b>Results</b><div class='sline'><span>Report cards published</span><b>${d.results.published}</b></div>${d.results.average ? `<div class='sline'><span>School average</span><b>${d.results.average}</b></div>` : ''}</div>` : ''}
</div></div>`;
};

// Where each "waiting for you" item opens.
const INBOX_PAGE = { fees: 'sfees', finance: 'sfin', payroll: 'spay', registration: 'scourse', results: 'sres' };

const greeting = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; };

document.addEventListener('click', async e => {
    if (e.target.closest('.sinbox[data-v="scourse"]')) { TAB.uc = 'queue'; redrawSchool('scourse'); return; }
    if (!e.target.closest('[data-brief]')) return;
    const b = e.target.closest('[data-brief]');
    b.disabled = true;
    b.textContent = 'Writing…';
    const r = await attempt(() => api.post('/api/school/briefing'));
    if (r) SC.briefing = r;
    redrawSchool('sdash');
});
