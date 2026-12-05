// ======================================================================
// charts.js
// Hand-drawn SVG charts and the month calendar grid.
// ======================================================================

const WEEK_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const smoothPath = p => p.map((q, i) => i ? `C${(p[i - 1][0] + q[0]) / 2},${p[i - 1][1]} ${(p[i - 1][0] + q[0]) / 2},${q[1]} ${q[0]},${q[1]}` : `M${q[0]},${q[1]}`).join('');

// Learning activity: a week summary, then an area chart of the main series
// with the second series as a quieter line. Hover or tap a day to read it.
// o: { fmt, axis, la, lb, sa, sb, int }  (labels and number formatting)
const activityChart = (a, b, o = {}) => {
    const D = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const fmt = o.fmt || (v => String(v)), axis = o.axis || fmt;
    const w = 640, h = 230, px = 46, pr = 18, top = 22, bot = 34, ch = h - top - bot;
    const nice = x => { const e = 10 ** Math.floor(Math.log10(x)), f = x / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e; };
    const max = Math.max(...a, ...b, o.int ? 3 : 0.5), step = o.int ? Math.max(1, Math.ceil(nice(max / 3))) : nice(max / 3), ymax = step * Math.ceil(max / step);
    const X = i => px + i * (w - px - pr) / 6, Y = v => top + ch - v / ymax * ch;
    const P = d => d.map((v, i) => [X(i), Y(v)]);
    const sp = p => p.map((q, i) => i ? `C${(p[i - 1][0] + q[0]) / 2},${p[i - 1][1]} ${(p[i - 1][0] + q[0]) / 2},${q[1]} ${q[0]},${q[1]}` : `M${q[0]},${q[1]}`).join('');
    const pa = P(a), pb = P(b), base = top + ch;
    const id = 'ach' + (activityChart.n = (activityChart.n || 0) + 1);
    const today = (new Date().getDay() + 6) % 7, best = a.indexOf(Math.max(...a));
    const start = o.pick != null ? o.pick : (a[today] || b[today] ? today : best);
    const sum = v => v.reduce((s, x) => s + x, 0), round = v => Math.round(v * 10) / 10;
    const anim = activityChart.played ? '' : ' ach-anim';
    activityChart.played = true;
    let grid = '';
    for (let v = 0; v <= ymax + 1e-9; v += step)
        grid += `<line x1='${px}' x2='${w - pr}' y1='${Y(v)}' y2='${Y(v)}' class='ach-grid${v ? '' : ' z'}'/><text x='${px - 12}' y='${Y(v) + 4}' text-anchor='end' class='ach-y'>${axis(round(v))}</text>`;
    const tip = i => `<b>${D[i]}${i === today ? ' · Today' : ''}</b><span><i class='ka'></i>${o.la || 'Active'}<em>${fmt(a[i])}</em></span><span><i class='kb'></i>${o.lb || 'Review'}<em>${fmt(b[i])}</em></span>`;
    (activityChart.fmt = activityChart.fmt || {})[id] = fmt;
    const tops = pa.map((q, i) => Math.round(Math.min(q[1], pb[i][1])));
    return `<div class='ach${anim}' data-id='${id}' data-ach='${JSON.stringify([a, b, tops, today])}' data-def='${start}' data-on='${start}'>
<div class='ach-sum'><div><div class='sub'>${o.sa || 'This week'}</div><div class='big'>${fmt(round(sum(a)))}</div></div><div><div class='sub'>Best day</div><div class='big'>${a[best] ? `${D[best]} <span class='sub'>${fmt(a[best])}</span>` : '—'}</div></div><div><div class='sub'>${o.sb || 'Review'}</div><div class='big'>${fmt(round(sum(b)))}</div></div></div>
<div class='ach-plot'><svg viewBox='0 0 ${w} ${h}' width='100%' role='img' aria-label='Learning activity this week'>
<defs><linearGradient id='${id}' x1='0' x2='0' y1='0' y2='1'><stop offset='0' class='ach-s1'><animate attributeName='stop-opacity' values='.42;.26;.42' dur='6s' repeatCount='indefinite'/></stop><stop offset='1' class='ach-s2'/></linearGradient></defs>
${grid}
<rect class='ach-col' x='${X(start) - 22}' y='${top - 8}' width='44' height='${ch + 8}' rx='14'/>
<path d='${sp(pa)}L${X(6)},${base}L${X(0)},${base}Z' fill='url(#${id})' class='ach-area'/>
<path d='${sp(pb)}' pathLength='1' class='ach-b'/>
<path d='${sp(pa)}' pathLength='1' class='ach-a'/>
${pa.map((q, i) => `<circle cx='${q[0]}' cy='${q[1]}' r='4.5' class='ach-dt${i === start ? ' on' : ''}' data-i='${i}'/>`).join('')}
${D.map((x, i) => `<text x='${X(i)}' y='${h - 8}' text-anchor='middle' class='ach-x${i === today ? ' t' : ''}${i === start ? ' on' : ''}' data-i='${i}'>${x}</text>`).join('')}
</svg><div class='ach-tip${tops[start] < 80 ? ' dn' : ''}${start === 0 ? ' l' : start === 6 ? ' r' : ''}' style='left:${X(start) / w * 100}%;top:${tops[start] / h * 100}%'>${tip(start)}</div></div></div>`;
};

// Move the highlighted day with the pointer (mouse or touch).
(() => {
    const D = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const show = (el, i) => {
        if (el.dataset.on === String(i)) return;
        el.dataset.on = i;
        const vb = el.querySelector('svg').viewBox.baseVal, dots = el.querySelectorAll('.ach-dt'), x = +dots[i].getAttribute('cx');
        const [a, b, tops, today] = JSON.parse(el.dataset.ach), fmt = (activityChart.fmt || {})[el.dataset.id] || String;
        el.querySelector('.ach-col').setAttribute('x', x - 22);
        dots.forEach((d, k) => d.classList.toggle('on', k === i));
        el.querySelectorAll('.ach-x').forEach(t => t.classList.toggle('on', +t.dataset.i === i));
        const tip = el.querySelector('.ach-tip'), em = tip.querySelectorAll('em');
        tip.querySelector('b').textContent = D[i] + (i === today ? ' · Today' : '');
        em[0].textContent = fmt(a[i]);
        em[1].textContent = fmt(b[i]);
        tip.classList.toggle('dn', tops[i] < 80);
        tip.classList.toggle('l', i === 0);
        tip.classList.toggle('r', i === 6);
        tip.style.left = x / vb.width * 100 + '%';
        tip.style.top = tops[i] / vb.height * 100 + '%';
    };
    const at = (el, e) => {
        const r = el.querySelector('svg').getBoundingClientRect(), vb = el.querySelector('svg').viewBox.baseVal;
        const x = (e.clientX - r.left) / r.width * vb.width, dots = [...el.querySelectorAll('.ach-dt')];
        let best = 0, d = 1e9;
        dots.forEach((c, i) => { const k = Math.abs(+c.getAttribute('cx') - x); if (k < d) { d = k; best = i; } });
        return best;
    };
    document.addEventListener('pointermove', e => {
        const p = e.target.closest && e.target.closest('.ach-plot');
        if (p) show(p.parentElement, at(p.parentElement, e));
    });
    document.addEventListener('pointerdown', e => {
        const p = e.target.closest && e.target.closest('.ach-plot');
        if (p) show(p.parentElement, at(p.parentElement, e));
    });
    document.addEventListener('pointerout', e => {
        const p = e.target.closest && e.target.closest('.ach-plot');
        if (p && e.pointerType === 'mouse' && !p.contains(e.relatedTarget)) show(p.parentElement, +p.parentElement.dataset.def);
    });
})();

const barChart = (d, l, hi) => {
    const w = 300, h = 140, bw = (w - 20) / d.length, m = Math.max(1, ...d);
    return `<svg viewBox='0 0 ${w} ${h + 20}' width='100%' role='img' aria-label='Bar chart'>${d.map((v, i) => `<rect x='${10 + i * bw + 4}' y='${h - v / m * (h - 10)}' width='${bw - 8}' height='${v / m * (h - 10)}' rx='4' class='${i === hi ? 'b1' : 'b2'}'/><text x='${10 + i * bw + bw / 2}' y='${h + 14}' text-anchor='middle' class='ax'>${escapeHtml(l[i])}</text>`).join('')}</svg>`;
};

const donutChart = (n, share = 0.6) => `<svg viewBox='0 0 140 140' width='150' role='img' aria-label='Students'><circle cx='70' cy='70' r='52' class='d2' fill='none' stroke-width='16'/><circle cx='70' cy='70' r='52' class='d1' fill='none' stroke-width='16' stroke-dasharray='${(326.7 * share).toFixed(1)} 326.7' transform='rotate(-90 70 70)'/><text x='70' y='70' text-anchor='middle' style='font-size:22px;font-weight:600;fill:var(--tx)'>${n}</text><text x='70' y='88' text-anchor='middle' class='ax'>students</text></svg>`;

const progressRing = p => `<svg viewBox='0 0 44 44' width='64' role='img' aria-label='${p}% complete'><circle cx='22' cy='22' r='18' fill='none' stroke-width='5' class='d2'/><circle cx='22' cy='22' r='18' fill='none' stroke-width='5' class='d1' stroke-dasharray='${113 * p / 100} 113' transform='rotate(-90 22 22)'/><text x='22' y='26' text-anchor='middle' style='font-size:11px;font-weight:600;fill:var(--tx)'>${p}%</text></svg>`;

const trendChart = d => {
    const w = 560, h = 150, p = d.map((v, i) => [24 + i * (w - 48) / Math.max(d.length - 1, 1), h - 8 - v / 100 * (h - 20)]);
    return `<svg viewBox='0 0 ${w} ${h + 22}' width='100%' role='img' aria-label='Accuracy trend'><path d='${smoothPath(p)}' class='l1'/>${p.map((q, i) => `<circle cx='${q[0]}' cy='${q[1]}' r='4' class='b1'/><text x='${q[0]}' y='${h + 16}' text-anchor='middle' class='ax'>W${i + 1}</text>`).join('')}</svg>`;
};

const calendarGrid = () => {
    const now = new Date(), y = now.getFullYear(), m = now.getMonth(), f = (new Date(y, m, 1).getDay() + 6) % 7, days = new Date(y, m + 1, 0).getDate();
    let c = ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map(x => `<b>${x}</b>`).join('');
    for (let i = 0; i < f; i++)
        c += '<i></i>';
    for (let d = 1; d <= days; d++)
        c += `<span class='${d === now.getDate() ? 'today' : ''}'>${d}</span>`;
    return `<div class='cal'>${c}</div>`;
};

const monthLabel = () => new Date().toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
