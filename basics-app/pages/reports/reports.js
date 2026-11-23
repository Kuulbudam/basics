// ======================================================================
// reports.js
// Instructor reports: how your classes are doing.
// ======================================================================

const submissionPercent = s => s.score !== null && s.max_score ? Math.round(s.score / s.max_score * 100) : null;

pages.rep = () => {
    const tests = Object.values(TEST_DATA), subs = Object.values(SUBMISSION_DATA);
    const byTest = tests.map(t => {
        const p = subs.filter(s => s.test_id === t.id).map(submissionPercent).filter(x => x !== null);
        return { t, avg: p.length ? Math.round(p.reduce((a, b) => a + b, 0) / p.length) : null };
    }).filter(x => x.avg !== null).slice(0, 6);
    const perDay = [0, 0, 0, 0, 0, 0, 0];
    subs.forEach(s => { if (dayDiff(s.submitted_at) <= 6) perDay[(parseWhen(s.submitted_at).getDay() + 6) % 7]++; });
    return pageHeader('Reports', 'How your classes are doing.') + `<div class='row'><div class='card' style='flex:1 1 300px'><b>Average score by assignment</b>${byTest.length ? barChart(byTest.map(x => x.avg), byTest.map(x => x.t.title.replace(/^[A-Z]{3} \d{3} /, '').slice(0, 7)), byTest.length - 1) : `<p class='sub'>No marked work yet.</p>`}</div><div class='card' style='flex:1 1 300px'><b>Submissions per day (last 7 days)</b>${barChart(perDay, WEEK_DAYS, todayIndex())}</div></div><div class='card' style='margin-top:14px'><b>Most missed concepts</b>${(STATS.missed_concepts || []).length ? table(['Concept', 'Times missed'], STATS.missed_concepts.map(c => [E(c[0]), c[1]])) : `<p class='sub'>No missed concepts yet.</p>`}</div>`;
};
