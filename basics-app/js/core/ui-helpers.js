// ======================================================================
// ui-helpers.js
// Functions that build repeated pieces of HTML: stat cards, tables, page headers, form fields, list rows, chips, progress bars.
// ======================================================================

const statCard = (a, b) => `<div class="card"><div class="sub">${a}</div><div class="big">${b}</div></div>`;

const table = (h, r) => `<div style="overflow-x:auto"><table class="tb"><tr>${h.map(x => `<th>${x}</th>`).join("")}</tr>${r.map(x => `<tr>${x.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</table></div>`;

const statProgressCard = (a, v, t, p) => `<div class='card'><div class='sub'>${a}</div><div><span class='big' style='font-size:22px'>${v}</span> <span class='sub'>${t}</span></div><div class='mb'><i style='width:${p}%'></i></div></div>`;

const pageHeader = (t, s, r = '') => `<div class='row phd' style='justify-content:space-between;align-items:flex-end;margin-bottom:16px'><div class='phd-t'><h1 style='margin:0'>${t}</h1><p class='sub' style='margin:4px 0 0'>${s}</p></div><div class='phd-a'>${r}</div></div>`;

const inputField = (l, t = 'text', v = '', p = '') => `<label class='fl'>${l}<input type='${t}' value='${v}' placeholder='${p}'></label>`;

const textareaField = (l, p) => `<label class='fl'>${l}<textarea class='ans' placeholder='${p}'></textarea></label>`;

const listRow = (a, b, c, d) => `<div class='li'><div><b>${a}</b><div class='sub'>${b}</div></div><span class='b'>${c}</span>${d}</div>`;

const toggleRow = (id, l, on) => `<div class='li'><label for='${id}'>${l}</label><input id='${id}' type='checkbox' ${on ? 'checked' : ''}></div>`, chipRow = a => `<div class='chips' style='margin-top:8px'>${a.map(x => `<button>${x}</button>`).join('')}</div>`, progressBar = p => `<div class='mb'><i style='width:${Math.max(0, Math.min(100, p))}%'></i></div>`;

const statusChip = s => `<span class='b${s === 'On track' || s === 'Active' ? ' ok' : ''}'>${escapeHtml(s)}</span>`;

const selectField = (l, a, k, o, S) => `<label class='fl'>${l}<select class='ci' data-${a}='${k}'>${o.map(x => `<option${S[k] === x ? ' selected' : ''}>${escapeHtml(x)}</option>`).join('')}</select></label>`;

const multiSelectField = (l, o, s) => `<label class='fl'>${escapeHtml(l)}<select multiple data-ph='All' aria-label='${escapeHtml(l)}'>${o.map(x => `<option${s.includes(x) ? ' selected' : ''}>${escapeHtml(x)}</option>`).join('')}</select></label>`;

const heroHeader = (pill, sub, title, s2, p, l1, l2) => `<div class='row' style='justify-content:space-between;align-items:flex-start'><div><span class='b' style='background:var(--crt);color:#fff;padding:6px 14px'>${pill}</span> <span class='sub'>${sub}</span><h1 style='margin:10px 0 4px'>${title}</h1><p class='sub' style='margin:0'>${s2}</p></div><div class='card' style='display:flex;gap:14px;align-items:center'>${progressRing(p)}<div><div class='sub' style='font-size:11px'>${l1}</div><b style='font-size:20px'>${l2}</b></div></div></div>`;

const sampleNote = m => `<div class='alert'><span><b>Sample only</b><br><span class='sub'>${m}</span></span></div>`;
