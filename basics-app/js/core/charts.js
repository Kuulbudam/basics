// ======================================================================
// charts.js
// Hand-drawn SVG charts and the month calendar grid.
// ======================================================================

const WEEK_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

const smoothPath = p => p.map((q, i) => i ? `C${(p[i - 1][0] + q[0]) / 2},${p[i - 1][1]} ${(p[i - 1][0] + q[0]) / 2},${q[1]} ${q[0]},${q[1]}` : `M${q[0]},${q[1]}`).join('');

const learningChart = (a, b) => {
    const w = 560, h = 170, top = Math.max(4, ...a, ...b), pt = d => d.map((v, i) => [24 + i * (w - 48) / 6, h - 8 - v / top * (h - 24)]);
    return `<svg viewBox='0 0 ${w} ${h + 22}' width='100%' role='img' aria-label='Learning activity this week'><path d='${smoothPath(pt(b))}' class='l2'/><path d='${smoothPath(pt(a))}' class='l1'/>${WEEK_DAYS.map((x, i) => `<text x='${24 + i * (w - 48) / 6}' y='${h + 16}' text-anchor='middle' class='ax'>${x}</text>`).join('')}</svg>`;
};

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
