// ======================================================================
// landing.js
// Landing page shown before login (markup only). The motion (education clips
// inside the logo circle, the scroll scene, stacked cards) is in
// landing-clips.js; the styles in landing.css.
// Buttons with data-lg open sign-in; data-acct='rogue' preselects the account type.
// ======================================================================

function renderLanding() {
    return `<nav class='Ln' id='Ln'><span class='logo Llogo'>Basics <em>by Diurnal</em></span><span class='Lnl'><a href='#n-how'>How it works</a><a href='#n-teach'>For instructors</a><a href='#n-price'>Pricing</a><a href='#n-faq'>FAQ</a><i></i><button data-lg>Log in</button></span><button class='Lpill' data-lg data-acct='rogue'>Get Basics free</button></nav>

<section class='Lsc' id='Lsc'><div class='Lsc-st' id='Lscst'>
<div class='Lbox' id='Lbox' aria-hidden='true'><canvas id='Lclip'></canvas><div class='Lshade' id='Lshade'></div></div>
<svg class='Llogo2' id='Llogo2' viewBox='0 0 100 100' aria-hidden='true'><use href='#atomP'/></svg>
<div class='Lhero-c' id='Lhc'>
<h1 class='Lh1'><span class='Lw'><span>Find out</span></span><span class='Lw'><span>why it</span></span><span class='Lw'><span><i>went wrong</i></span></span></h1>
<div class='Loffer Lfade'><span class='Lk'>For every subject</span><b>Not just that it did. Basics reads a student's work, finds the first step that broke, and rebuilds the concept behind it.</b><button class='Lpill Lfull' data-lg data-acct='rogue'>Get started free</button></div>
<a class='Lghost Lfull Lfade' href='#n-price'>View all plans</a>
<p class='Lfine Lfade'>Rogue plan for individual learners, $2 a month. Team and Institution plans available. <button data-lg>Bring Basics to your school</button></p>
</div>
<svg class='Llogo2 Llogo3' id='Llogo3' viewBox='0 0 100 100' aria-hidden='true'><use href='#atomP'/></svg>
<div class='Lstate-t' id='Lstt'><h2>As the home of understanding, Basics is where students and instructors meet the concept behind every mistake.</h2><p>It's the place to see the first wrong step. The place that turns a red mark into something you actually learn.</p></div>
<button class='Lpz' data-pz aria-label='Pause animation'><svg viewBox='0 0 24 24'><path d='M8 5v14M16 5v14'/></svg></button>
</div></section>

<section class='Lfeat' id='n-how'>
<div class='Lkick rv'><svg viewBox='0 0 100 100' class='Lmini'><circle cx='50' cy='50' r='49' fill='#000' stroke='rgba(255,255,255,.3)' stroke-width='2'/><use href='#atomP' fill='#fff'/></svg> Basics for students</div>
<h2 class='Lh2 rv'>With understanding that never stops</h2>
<div class='L4'>
<div class='rv'><svg viewBox='0 0 24 24'><circle class='f' cx='10.5' cy='10.5' r='6.5'/><circle cx='10.5' cy='10.5' r='6.5'/><path d='M20 20l-4.8-4.8M8 10.5h5'/></svg><b>Finds the first wrong step</b><p>Traces the working step by step and separates the visible mistake from the concept underneath.</p></div>
<div class='rv'><svg viewBox='0 0 24 24'><path class='f' d='M15.5 4.5l4 4L9 19l-5 1 1-5z'/><path d='M15.5 4.5l4 4L9 19l-5 1 1-5zM13 7l4 4'/></svg><b>Reads handwriting</b><p>Handwritten pages as well as typed answers, with the transcription to check against the original.</p></div>
<div class='rv'><svg viewBox='0 0 24 24'><path class='f' d='M12 3.5l8.5 4.5L12 12.5 3.5 8z'/><path d='M12 3.5l8.5 4.5L12 12.5 3.5 8zM3.5 12l8.5 4.5 8.5-4.5M3.5 16l8.5 4.5 8.5-4.5'/></svg><b>Rebuilds in three phases</b><p>Concept, Understanding, then Implementation, each with its own question.</p></div>
<div class='rv'><svg viewBox='0 0 24 24'><circle class='f' cx='12' cy='12' r='8.5'/><circle cx='12' cy='12' r='8.5'/><path d='M8 12.3l2.7 2.7L16 9.5'/></svg><b>Mastery for every submission</b><p>Even correct answers get a check, so understanding is shown, not assumed.</p></div>
</div>
<div class='Lbtns rv'><button class='Lpill' data-lg data-acct='rogue'>Get started free</button><a class='Lghost' href='#n-price'>View all plans</a></div>
<p class='Lfine Lc rv'>Basics only grades when an instructor sets the marking rules. Otherwise you get the diagnosis without a score.</p>
</section>

<div class='Lfloat' aria-hidden='true'><svg viewBox='0 0 100 100' id='Lfloat'><defs><linearGradient id='Lg1' x1='0' y1='0' x2='1' y2='1'><animateTransform attributeName='gradientTransform' type='rotate' values='0 .5 .5;360 .5 .5' dur='8s' repeatCount='indefinite'/><stop offset='0' stop-color='#ff8fb1'/><stop offset='.5' stop-color='#a78bfa'/><stop offset='1' stop-color='#5eead4'/></linearGradient></defs><use href='#atomP' fill='url(#Lg1)'/></svg></div>

<section class='Lsec'>
<h2 class='Lh2 rv'>Made for how you learn</h2><p class='Llead rv'>Where the gap shows up first, and understanding goes deeper.</p>
<div class='Lstack'>
<article class='Lst' style='--c:#c8501f'><div class='Ldev'><div class='Lui'><small>GET 201 · Quiz 2</small><div class='Lstep bad'><span>v = 100 × 20</span><em>First invalid step</em></div><div class='Lstep'><span>2000 m/s</span></div><div class='Ldx'><b>Diagnosis</b>Distance was multiplied by time. Velocity is distance divided by time.</div></div></div><div class='Lst-t'><span class='Lk'>Diagnosis</span><h3>Find the first step that broke, not just the wrong answer</h3></div></article>
<article class='Lst' style='--c:#5d7a24'><div class='Ldev Lpaper'><div class='Lpage'><svg viewBox='0 0 200 120'><path d='M10 20c20-8 30 6 48-2s26 4 40-3M10 46c14-6 34 5 52-1s30 3 50-2M10 72c22-6 28 4 46 0M10 98c16-4 26 3 40-1'/></svg><div class='Lpg-r'><small>Transcription</small><b>F = m + a</b><small>Step 2 · checked against the original</small></div></div></div><div class='Lst-t'><span class='Lk'>Handwriting</span><h3>Reads handwritten pages as well as typed answers</h3></div></article>
<article class='Lst' style='--c:#6456f0'><div class='Ldev'><div class='Lui'><small>Basics roadmap</small><div class='Lph done'><span>✓ Concept</span><em>Done</em></div><div class='Lph cur'><span>Understanding</span><em>Current</em></div><div class='Lph'><span>Implementation</span><em>Next</em></div><div class='Lph lock'><span>Mastery check</span><em>Locked</em></div></div></div><div class='Lst-t'><span class='Lk'>Three phases</span><h3>Rebuild it in three phases, then prove it</h3></div></article>
<article class='Lst' style='--c:#c13fa6'><div class='Ldev'><div class='Lui Lnote'><small>PSD 301 · The Human Skull</small><p>The <mark>skull</mark> has a <mark>cranium</mark> that protects the brain. Its bones meet at <mark>sutures</mark>.</p><div class='Lchips'><span>Skull</span><span>›</span><span>Cranium</span><span>›</span><span class='on'>Sutures</span></div></div></div><div class='Lst-t'><span class='Lk'>Basics Thread</span><h3>Every idea connects. Follow a concept down to its parts and back.</h3></div></article>
</div>

<h2 class='Lh2 rv' id='n-teach' style='margin-top:120px'>The best place to teach your class</h2><p class='Llead rv'>Your students are already here. Diagnosing, marking and rebuilding together.</p>
<div class='Lstack'>
<article class='Lst' style='--c:#2f8a68'><div class='Ldev'><div class='Lui'><small>Marking rules · Quiz 2</small><div class='Lrow'><span>Correct formula</span><b>1</b></div><div class='Lrow'><span>Correct substitution</span><b>1</b></div><div class='Lrow'><span>Answer with unit</span><b>1</b></div><div class='Lrow hl'><span>Only the final step is wrong</span><b>+1</b></div></div></div><div class='Lst-t'><span class='Lk'>For instructors</span><h3>Marking rules you control, including partial credit</h3></div></article>
<article class='Lst' style='--c:#2f5ec4'><div class='Ldev'><div class='Lui'><small>Integrity indicators</small><div class='Lrow'><span>Handwriting similarity</span><em class='ok'>No close match</em></div><div class='Lrow'><span>AI-writing risk</span><em class='ok'>Low</em></div><p class='Lmut'>Evidence for your review, not a finding. A person decides.</p></div></div><div class='Lst-t'><span class='Lk'>Integrity</span><h3>Evidence, not accusations</h3></div></article>
<article class='Lst' style='--c:#b3462f'><div class='Ldev'><div class='Lui'><small>Most missed concepts</small><div class='Lbar'><span>Velocity</span><i style='--w:90%'></i></div><div class='Lbar'><span>Newton's Second Law</span><i style='--w:70%'></i></div><div class='Lbar'><span>Units</span><i style='--w:45%'></i></div></div></div><div class='Lst-t'><span class='Lk'>Class gaps</span><h3>See where the whole class gets stuck</h3></div></article>
</div>
</section>

<section class='Lsec'>
<h2 class='Lh2 rv'>Everything you study, right here</h2><p class='Llead rv'>Whatever the course, there's a concept to dive into.</p>
<div class='Ltiles'>
<div class='Ltile rv'><div class='Lart a1'><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class='Ltile-t'><b>Every subject</b><p>Physics, Biology, Chemistry, Medicine, Engineering, Law, Languages and more.</p></div></div>
<div class='Ltile rv'><div class='Lart a2'><i></i><i></i><i></i><i></i></div><div class='Ltile-t'><b>Your school's data stays yours</b><p>Each school's work is kept separate, with roles for students, instructors and admins.</p></div></div>
</div>
</section>

<section class='Lany' id='Lany'>
<h2 class='Lh2 rv'>Learn with Basics anywhere</h2><p class='Llead rv'>From the lecture hall to a study group to your own notes, your Basics is right there.</p>
<div class='Lpics'>
<div class='Lpic p1' data-px='.06'><div class='Lpic-a'><svg viewBox='0 0 24 24'><path class='f' d='M12 6.5C10.4 5 8 4.5 4.5 4.5v13c3.5 0 5.9.5 7.5 2z'/><path d='M12 6.5C10.4 5 8 4.5 4.5 4.5v13c3.5 0 5.9.5 7.5 2 1.6-1.5 4-2 7.5-2v-13C16 4.5 13.6 5 12 6.5zM12 6.5v13'/></svg></div><b>In class</b><p>Join a course with a code. Lesson notes open their own Basics for every highlighted concept.</p></div>
<div class='Lpic p2' data-px='-.04'><div class='Lpic-a'><svg viewBox='0 0 24 24'><circle class='f' cx='9' cy='8' r='3.5'/><circle cx='9' cy='8' r='3.5'/><path d='M2.5 20c.9-3.3 3.4-5 6.5-5s5.6 1.7 6.5 5M16 4.6a3.5 3.5 0 0 1 0 6.8M18 15.3c1.7.7 2.9 2.3 3.5 4.7'/></svg></div><b>In a study group</b><p>Shared threads for your team, so everyone follows the same concept down to its parts.</p></div>
<div class='Lpic p3' data-px='.09'><div class='Lpic-a'><svg viewBox='0 0 24 24'><path class='f' d='M7 3h6.5L19 8.5V18a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3z'/><path d='M7 3h6.5L19 8.5V18a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3zM13 3v6h6M8.5 13h7M8.5 16.5h5'/></svg></div><b>On your own</b><p>Upload your own work and notes as a rogue learner. A Basics for every concept you miss.</p></div>
</div>
</section>

<section class='Lworld'>

<h2 class='Lh2 rv'>The world is learning here.</h2><p class='Llead rv'>Understand why, not just what.</p>
<div class='Lplans' id='n-price'>
<div class='Lplan rv' style='--pc:#ff7a93'><span class='Lptag'>Start free</span><div class='Lpk'><svg viewBox='0 0 100 100'><circle cx='50' cy='50' r='49' fill='#000' stroke='rgba(255,255,255,.3)' stroke-width='2'/><use href='#atomP' fill='#fff'/></svg> Basics</div><h3>Rogue</h3><p class='Lpr'>$2 / month</p><ul><li>Upload your own work and notes</li><li>A Basics for every concept you miss</li><li>Mastery checks</li></ul><button class='Lpb' data-lg data-acct='rogue'>Get started</button><p class='Lfine Lc'>For individual learners. No school needed.</p></div>
<div class='Lplan rv' style='--pc:#a6e9d5'><span class='Lptag'>Study groups</span><div class='Lpk'><svg viewBox='0 0 100 100'><circle cx='50' cy='50' r='49' fill='#000' stroke='rgba(255,255,255,.3)' stroke-width='2'/><use href='#atomP' fill='#fff'/></svg> Basics</div><h3>Team</h3><p class='Lpr'>$3 / month</p><ul><li>Everything in Rogue</li><li>Shared threads for a study group</li></ul><button class='Lpb' data-lg>Join us</button><p class='Lfine Lc'>For friends and classmates learning together.</p></div>
<div class='Lplan rv' style='--pc:#ffad8a'><div class='Lpk'><svg viewBox='0 0 100 100'><circle cx='50' cy='50' r='49' fill='#000' stroke='rgba(255,255,255,.3)' stroke-width='2'/><use href='#atomP' fill='#fff'/></svg> Basics</div><h3>Institution</h3><p class='Lpr'>$5 / semester</p><ul><li>Instructor and admin tools</li><li>Marking rules</li><li>School data isolation</li></ul><button class='Lpb' data-lg>Start institution setup</button><p class='Lfine Lc'>For schools, departments and faculties.</p></div>
</div>
<p class='Lc rv' style='margin-top:30px'><button class='Lul' data-lg data-acct='rogue'>Or get started with Basics for free.</button></p>
</section>

<section class='Lsec Lfaq' id='n-faq'><h2 class='Lh2 rv'>Questions</h2>
<details class='rv'><summary>Does Basics work for every subject?</summary><p>It is built to. Each subject still needs its own marking criteria and checking, and Basics uses your notes and rubrics for that.</p></details>
<details class='rv'><summary>Can it read handwriting?</summary><p>Yes. It transcribes handwritten pages and you can check the transcription against the original.</p></details>
<details class='rv'><summary>Does it grade my students?</summary><p>Only when you set the marking rules. Otherwise you get the diagnosis without a score.</p></details>
<details class='rv'><summary>How does it handle AI-writing detection?</summary><p>As an indicator with its evidence and limits. Detectors can be wrong, so a person always decides.</p></details>
</section>

<footer class='Lfoot'><span class='logo Llogo'>Basics</span><div><b>Product</b><a href='#n-how'>How it works</a><a href='#n-price'>Pricing</a><a href='#n-faq'>FAQ</a></div><div><b>For schools</b><a href='#n-teach'>Instructors</a><button data-lg>Admins</button><button data-lg>Institution setup</button></div><div><b>Plans</b><button data-lg data-acct='rogue'>Rogue</button><button data-lg>Team</button><button data-lg>Institution</button></div><div><b>Diurnal</b><span>About</span><span>Contact</span></div><div class='Lsoc'><span aria-label='Instagram'><svg viewBox='0 0 24 24'><rect x='3' y='3' width='18' height='18' rx='5'/><circle cx='12' cy='12' r='4'/></svg></span><span aria-label='X'><svg viewBox='0 0 24 24'><path d='M4 4l16 16M20 4L4 20'/></svg></span><span aria-label='Facebook'><svg viewBox='0 0 24 24'><path d='M15 3h-2a4 4 0 0 0-4 4v3H7v4h2v7h4v-7h3l1-4h-4V7a1 1 0 0 1 1-1h2z'/></svg></span></div>
<div class='Lfb'><span>Legal</span><span>Privacy</span><span>Cookies</span><span>Accessibility</span><span style='margin-left:auto'>© 2026 Diurnal</span></div></footer>`;
}

// Sign-in and "Get started" buttons: hide the landing page to show the sign-in
// screen behind it (data-acct also picks the account type in login.js).
document.addEventListener('click', e => {
    if (e.target.closest('#land [data-lg]')) {
        $('#land').style.display = 'none';
        window.scrollTo(0, 0);
    }
});
