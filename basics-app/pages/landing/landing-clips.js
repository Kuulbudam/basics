// ======================================================================
// landing-clips.js
// Landing page motion, started once by main.js after the markup is in place.
//   * Education clips drawn live on a canvas (no video files): maths, languages,
//     law, literature, economics, history, code, medicine, art and science.
//   * The hero circle shows the clips behind a still logo; on scroll it grows
//     into the full-width statement panel while the logo zooms and fades.
//   * Reveal-on-scroll, stacked cards, parallax tiles, background colour change.
// Everything stops for people who ask for reduced motion.
// ======================================================================

// ---- Landing page motion ----
function startLanding(){const L=document.getElementById('land');if(!L||L.dataset.started)return;L.dataset.started='1';
const RM=matchMedia('(prefers-reduced-motion: reduce)').matches,cl=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)),lp=(a,b,t)=>a+(b-a)*t,ez=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{root:L,threshold:.12,rootMargin:'0px 0px -6% 0px'});
L.querySelectorAll('.rv').forEach(el=>io.observe(el));

/* ---------- Education clips, drawn live on a canvas ---------- */
const cv=L.querySelector('#Lclip'),cx=cv.getContext('2d');let CW=0,CH=0,DPR=Math.min(devicePixelRatio||1,2);
const grain=document.createElement('canvas');grain.width=grain.height=160;{const g=grain.getContext('2d'),d=g.createImageData(160,160);for(let i=0;i<d.data.length;i+=4){const v=Math.random()*255;d.data[i]=d.data[i+1]=d.data[i+2]=v;d.data[i+3]=255}g.putImageData(d,0,0)}
const rnd=(s=>()=>(s=(s*9301+49297)%233280)/233280)(7),SM=[...Array(14)].map(()=>[rnd(),rnd(),.08+rnd()*.18,rnd()]);
const reveal=(t,x,y,txt,font,col,d0,dur=1.1)=>{cx.font=font;const w=cx.measureText(txt).width,f=cl((t-d0)/dur);if(f<=0)return;cx.save();cx.beginPath();cx.rect(x-4,y-200,w*f+8,400);cx.clip();cx.fillStyle=col;cx.fillText(txt,x,y);cx.restore()};
const bg=(a,b)=>{const g=cx.createLinearGradient(0,0,CW,CH);g.addColorStop(0,a);g.addColorStop(1,b);cx.fillStyle=g;cx.fillRect(0,0,CW,CH)};
const S=[
 // Chalkboard of equations
 (t,w,h)=>{bg('#16463f','#0a2421');cx.save();cx.translate(-t*14,0);
  SM.forEach(s=>{cx.fillStyle=`rgba(255,255,255,${s[2]*.25})`;cx.beginPath();cx.ellipse(s[0]*w*1.3,s[1]*h,w*.12,h*.05,s[3]*3,0,7);cx.fill()});
  const z=h*.075,F=`italic 600 ${z}px Georgia,serif`,C='rgba(245,245,235,.92)';
  [['E = mc²',.42,.2,0],['v = d ÷ t',.62,.38,.5],['F = m × a',.4,.58,1],['∫ sin x dx = −cos x + C',.5,.8,1.5],['a² + b² = c²',.86,.62,2],['Δx = v·t',.8,.24,2.4]].forEach(e=>reveal(t,e[1]*w,e[2]*h,e[0],F,C,e[3]));
  cx.strokeStyle='rgba(245,245,235,.6)';cx.lineWidth=h*.006;cx.lineCap='round';const u=cl((t-1.3)/.8);cx.beginPath();cx.moveTo(.4*w,.6*h+z*.3);cx.lineTo(.4*w+u*z*4.6,.6*h+z*.35);cx.stroke();cx.restore()},
 // Graph being plotted
 (t,w,h)=>{bg('#2aa7d8','#0c5c8c');const s=h*.06,ox=w*.38,oy=h*.55;cx.strokeStyle='rgba(255,255,255,.18)';cx.lineWidth=1;
  for(let x=(ox%s);x<w;x+=s){cx.beginPath();cx.moveTo(x,0);cx.lineTo(x,h);cx.stroke()}for(let y=(oy%s);y<h;y+=s){cx.beginPath();cx.moveTo(0,y);cx.lineTo(w,y);cx.stroke()}
  cx.strokeStyle='rgba(255,255,255,.7)';cx.lineWidth=2;cx.beginPath();cx.moveTo(0,oy);cx.lineTo(w,oy);cx.moveTo(ox,0);cx.lineTo(ox,h);cx.stroke();
  const P=(fn,col,d0,lw)=>{const e=ox+(w-ox)*cl((t-d0)/3);cx.strokeStyle=col;cx.lineWidth=lw;cx.shadowColor=col;cx.shadowBlur=18;cx.beginPath();for(let x=ox-w*.1;x<=e;x+=3){const y=oy-fn((x-ox)/(s*2))*s*2.4;x<=ox-w*.1+1?cx.moveTo(x,y):cx.lineTo(x,y)}cx.stroke();cx.shadowBlur=0;cx.fillStyle='#fff';cx.beginPath();cx.arc(e,oy-fn((e-ox)/(s*2))*s*2.4,h*.012,0,7);cx.fill()};
  P(Math.sin,'#ffffff',0,h*.008);P(x=>Math.cos(x)*.6,'#ffe08a',.8,h*.005);
  reveal(t,w*.55,h*.2,'y = sin x',`italic 600 ${h*.06}px Georgia,serif`,'#fff',.3);reveal(t,w*.74,h*.88,"f′(x) = cos x",`italic 600 ${h*.05}px Georgia,serif`,'#ffe08a',1.2)},
 // Atom and molecules
 (t,w,h)=>{const g=cx.createRadialGradient(w*.65,h*.5,0,w*.65,h*.5,h);g.addColorStop(0,'#5b2bb0');g.addColorStop(1,'#140a2e');cx.fillStyle=g;cx.fillRect(0,0,w,h);
  const X=w*.68,Y=h*.5,R=h*.36;cx.lineWidth=h*.006;for(let i=0;i<3;i++){const a=i*Math.PI/3+t*.25;cx.save();cx.translate(X,Y);cx.rotate(a);cx.strokeStyle='rgba(200,180,255,.55)';cx.beginPath();cx.ellipse(0,0,R,R*.36,0,0,7);cx.stroke();const q=t*(1.4+i*.35)+i*2;cx.fillStyle='#fff';cx.shadowColor='#c9b6ff';cx.shadowBlur=20;cx.beginPath();cx.arc(Math.cos(q)*R,Math.sin(q)*R*.36,h*.016,0,7);cx.fill();cx.restore()}
  cx.shadowBlur=40;cx.shadowColor='#ff7a93';cx.fillStyle='#ff9fb2';cx.beginPath();cx.arc(X,Y,h*.04,0,7);cx.fill();cx.shadowBlur=0;
  const hx=w*.2+Math.sin(t*.6)*10,hy=h*.3,hr=h*.08;cx.strokeStyle='rgba(255,255,255,.5)';cx.lineWidth=h*.005;cx.beginPath();for(let i=0;i<7;i++){const a=i*Math.PI/3+t*.2;cx.lineTo(hx+Math.cos(a)*hr,hy+Math.sin(a)*hr)}cx.stroke();
  [['H₂O',.14,.72,.2],['e⁻',.9,.18,.7],['6.022 × 10²³',.82,.9,1.2]].forEach(e=>reveal(t,e[1]*w,e[2]*h,e[0],`600 ${h*.05}px Georgia,serif`,'rgba(255,255,255,.85)',e[3]))},
 // Notebook: the first wrong step gets circled
 (t,w,h)=>{bg('#cfc3a6','#a8987a');cx.save();cx.translate(0,-t*6);const lh=h*.085;cx.strokeStyle='rgba(60,90,160,.35)';cx.lineWidth=1.5;for(let y=lh;y<h+60;y+=lh){cx.beginPath();cx.moveTo(0,y);cx.lineTo(w,y);cx.stroke()}
  cx.strokeStyle='rgba(200,50,60,.55)';cx.beginPath();cx.moveTo(w*.33,0);cx.lineTo(w*.33,h+60);cx.stroke();
  const F=`600 ${lh*.78}px Caveat,cursive`,ink='#1f2a44';reveal(t,w*.37,lh*2-6,'A car travels 100 m in 20 s.',F,ink,0,1);reveal(t,w*.37,lh*3.2-6,'Step 1:  v = 100 × 20',F,ink,.9,.9);reveal(t,w*.37,lh*4.4-6,'v = 2000 m/s',F,ink,1.6,.7);
  const c=cl((t-2.3)/.8);if(c>0){cx.strokeStyle='#d6283f';cx.lineWidth=h*.008;cx.lineCap='round';cx.beginPath();cx.ellipse(w*.37+lh*4.1,lh*3.2-lh*.28,lh*4.6,lh*.62,-.04,-.4,-.4+c*6.6);cx.stroke()}
  reveal(t,w*.62,lh*5.6-6,'← first wrong step',`600 ${lh*.7}px Caveat,cursive`,'#d6283f',2.9,.6);reveal(t,w*.37,lh*6.8-6,'✓  v = d ÷ t = 5 m/s',F,'#1d7a4f',3.3,.8);cx.restore()},
 // Geometry
 (t,w,h)=>{bg('#e06a2c','#7a2a0c');const X=w*.68,Y=h*.5,s=h*.22;cx.save();cx.translate(X,Y);cx.rotate(Math.sin(t*.5)*.25);cx.strokeStyle='#fff';cx.lineWidth=h*.007;cx.lineJoin='round';cx.beginPath();cx.moveTo(-s,s*.6);cx.lineTo(s,s*.6);cx.lineTo(-s,-s*.7);cx.closePath();cx.stroke();cx.strokeRect(-s,s*.6-h*.04,h*.04,h*.04);
  cx.fillStyle='#fff';cx.font=`italic 600 ${h*.05}px Georgia,serif`;cx.fillText('a',-s-h*.06,0);cx.fillText('b',-h*.02,s*.6+h*.07);cx.fillText('c',h*.02,-h*.04);cx.restore();
  cx.strokeStyle='rgba(255,255,255,.5)';cx.lineWidth=h*.004;cx.beginPath();cx.arc(w*.2,h*.3,h*.13,0,Math.PI*2*cl(t/2));cx.stroke();cx.beginPath();cx.moveTo(w*.2,h*.3);cx.lineTo(w*.2+Math.cos(t)*h*.13,h*.3+Math.sin(t)*h*.13);cx.stroke();
  reveal(t,w*.3,h*.86,'a² + b² = c²',`italic 700 ${h*.065}px Georgia,serif`,'#fff',.4);reveal(t,w*.1,h*.55,'A = πr²',`italic 600 ${h*.05}px Georgia,serif`,'rgba(255,255,255,.85)',1);
  cx.font=`600 ${h*.035}px Georgia,serif`;cx.fillStyle='rgba(255,255,255,.25)';cx.fillText('3.14159265358979323846264338327950288419716939937510582097494459',w-((t*60)%(w*2.2)),h*.08)}
];

/* More fields so every subject shows up in the clips */
const ser=(z,s='italic 600')=>`${s} ${z}px Georgia,serif`;
const S2={
 lang:(t,w,h)=>{bg('#1d2a5c','#0d1430');const W=[['Bonjour','French'],['Hola','Spanish'],['你好','Chinese · nǐ hǎo'],['Ẹ káàárọ̀','Yoruba'],['Sannu','Hausa'],['Nnọọ','Igbo'],['مرحبا','Arabic'],['Hello','English']];
  W.forEach((e,n)=>{const col=n%3,row=Math.floor(n/3),x=w*(.36+col*.22)+Math.sin(t*.8+n)*6,y=h*(.2+row*.28)+Math.cos(t*.7+n)*6,a=cl((t-n*.25)/.5);if(a<=0)return;cx.save();cx.globalAlpha=a;cx.translate(x,y);cx.rotate((n%2?1:-1)*.04);
   cx.fillStyle='rgba(255,255,255,.1)';cx.strokeStyle='rgba(255,255,255,.28)';cx.lineWidth=1.5;cx.beginPath();cx.roundRect(-w*.095,-h*.09,w*.19,h*.16,14);cx.fill();cx.stroke();
   cx.fillStyle='#fff';cx.textAlign='center';cx.font=`700 ${h*.055}px Archivo,system-ui`;cx.fillText(e[0],0,0);cx.font=`500 ${h*.026}px Archivo,system-ui`;cx.fillStyle='rgba(200,215,255,.85)';cx.fillText(e[1],0,h*.045);cx.restore()})},
 law:(t,w,h)=>{bg('#2b2216','#120d07');const X=w*.68,Y=h*.3,a=Math.sin(t*1.3)*.12;cx.strokeStyle='#e8c77a';cx.fillStyle='#e8c77a';cx.lineWidth=h*.008;
  cx.beginPath();cx.moveTo(X,Y-h*.06);cx.lineTo(X,Y+h*.36);cx.moveTo(X-h*.08,Y+h*.36);cx.lineTo(X+h*.08,Y+h*.36);cx.stroke();
  cx.save();cx.translate(X,Y);cx.rotate(a);const R=h*.22;cx.beginPath();cx.moveTo(-R,0);cx.lineTo(R,0);cx.stroke();
  [-R,R].forEach(px=>{cx.save();cx.translate(px,0);cx.rotate(-a);cx.lineWidth=h*.004;cx.beginPath();cx.moveTo(0,0);cx.lineTo(-h*.06,h*.14);cx.moveTo(0,0);cx.lineTo(h*.06,h*.14);cx.stroke();cx.beginPath();cx.ellipse(0,h*.14,h*.07,h*.018,0,0,Math.PI);cx.fill();cx.restore()});cx.restore();
  reveal(t,w*.12,h*.72,'Donoghue v Stevenson [1932]',ser(h*.05),'#f4e7c8',.3);reveal(t,w*.12,h*.82,'Duty of care · § 2(1)',ser(h*.04,'600'),'rgba(244,231,200,.8)',1.2);
  const u=cl((t-2)/.7);cx.strokeStyle='#e8c77a';cx.lineWidth=h*.005;cx.beginPath();cx.moveTo(w*.12,h*.84);cx.lineTo(w*.12+u*w*.2,h*.84);cx.stroke()},
 lit:(t,w,h)=>{bg('#4a1626','#1c070e');const L1='Shall I compare thee to a summer’s day?',z=h*.06;reveal(t,w*.1,h*.45,L1,ser(z),'#fbeef0',.2,2);
  cx.font=ser(z);const tw=cx.measureText(L1).width;cx.fillStyle='rgba(255,200,210,.8)';cx.font=`700 ${h*.04}px Georgia,serif`;
  for(let n=0;n<10;n++){if(t<.5+n*.18)break;cx.fillText(n%2?'´':'˘',w*.1+tw*(n+.5)/10,h*.36)}
  const u=cl((t-2.4)/.6);cx.strokeStyle='#ff8fa6';cx.lineWidth=h*.005;cx.beginPath();cx.moveTo(w*.1+tw*.62,h*.48);cx.lineTo(w*.1+tw*(.62+.36*u),h*.48);cx.stroke();
  reveal(t,w*.52,h*.62,'metaphor → love as summer',`600 ${h*.05}px Caveat,cursive`,'#ff8fa6',2.9,.8);reveal(t,w*.1,h*.82,'Sonnet 18 · iambic pentameter',`500 ${h*.032}px Archivo,system-ui`,'rgba(251,238,240,.6)',1.6)},
 econ:(t,w,h)=>{bg('#123d2b','#06180f');const ox=w*.4,oy=h*.82,W2=w*.5,H2=h*.62;cx.strokeStyle='rgba(255,255,255,.7)';cx.lineWidth=2;cx.beginPath();cx.moveTo(ox,oy-H2);cx.lineTo(ox,oy);cx.lineTo(ox+W2,oy);cx.stroke();
  const D=u=>[ox+u*W2,oy-H2+u*H2*.9],Sx=u=>[ox+u*W2,oy-H2*.1-u*H2*.8],dr=(fn,col,d0)=>{const e=cl((t-d0)/1.4);cx.strokeStyle=col;cx.lineWidth=h*.008;cx.beginPath();for(let u=0;u<=e;u+=.02){const q=fn(u);u?cx.lineTo(q[0],q[1]):cx.moveTo(q[0],q[1])}cx.stroke()};
  dr(D,'#7fd6a8',.2);dr(Sx,'#ffd27a',.8);if(t>2.2){const q=D(.5),pr=1+Math.sin(t*4)*.25;cx.fillStyle='#fff';cx.beginPath();cx.arc(q[0],q[1],h*.014*pr,0,7);cx.fill();cx.setLineDash([6,6]);cx.strokeStyle='rgba(255,255,255,.5)';cx.lineWidth=2;cx.beginPath();cx.moveTo(ox,q[1]);cx.lineTo(q[0],q[1]);cx.lineTo(q[0],oy);cx.stroke();cx.setLineDash([])}
  cx.fillStyle='#fff';cx.font=ser(h*.045);cx.fillText('P',ox-h*.05,oy-H2+h*.03);cx.fillText('Q',ox+W2-h*.02,oy+h*.06);cx.fillStyle='#7fd6a8';cx.fillText('D',ox+W2*.95,oy-h*.02);cx.fillStyle='#ffd27a';cx.fillText('S',ox+W2*.95,oy-H2*.86);
  reveal(t,w*.08,h*.2,'Equilibrium',`700 ${h*.06}px Archivo,system-ui`,'#fff',2.4)},
 hist:(t,w,h)=>{bg('#5a4632','#231a10');const y=h*.55,x0=w*.06,x1=w*.96,e=cl(t/2.2);cx.strokeStyle='#f3e3c3';cx.lineWidth=h*.006;cx.beginPath();cx.moveTo(x0,y);cx.lineTo(x0+(x1-x0)*e,y);cx.stroke();
  [['1914','War begins',.12],['1945','War ends',.32],['1960','Nigeria independent',.52],['1989','Wall falls',.72],['2000','New millennium',.9]].forEach((d,n)=>{const x=x0+(x1-x0)*d[2];if(e<d[2])return;cx.fillStyle='#f3e3c3';cx.beginPath();cx.arc(x,y,h*.014,0,7);cx.fill();
   const up=n%2?1:-1,yy=up>0?h*.03:0;cx.font=`800 ${h*.05}px Archivo,system-ui`;cx.textAlign='center';cx.fillText(d[0],x,y+up*h*.09+yy);cx.font=`500 ${h*.028}px Archivo,system-ui`;cx.fillStyle='rgba(243,227,195,.75)';cx.fillText(d[1],x,y+up*h*.15+yy);cx.textAlign='left'})},
 code:(t,w,h)=>{bg('#14161f','#0a0b10');const L=['def velocity(d, t):','    # distance over time','    return d / t','','print(velocity(100, 20))','# 5.0'],z=h*.045,x=w*.12;let ch=Math.floor(t*28),y=h*.25;
  cx.fillStyle='rgba(255,255,255,.06)';cx.fillRect(x-w*.04,h*.12,w*.78,h*.7);cx.font=`500 ${z}px ui-monospace,Menlo,monospace`;
  L.forEach((ln,n)=>{const s=ln.slice(0,Math.max(0,ch));const was=ch;ch-=ln.length+1;cx.fillStyle=n===5?'#7fd6a8':n===1?'#8b93a8':/def|return|print/.test(ln)?'#ff9fb2':'#e6e9f2';cx.fillText(s,x,y);if(was>=0&&was<=ln.length&&Math.floor(t*2)%2===0){const cw=cx.measureText(s).width;cx.fillRect(x+cw+2,y-z*.8,z*.5,z)}y+=z*1.5})},
 med:(t,w,h)=>{bg('#0b2a2c','#041213');cx.strokeStyle='rgba(111,224,184,.12)';cx.lineWidth=1;const s=h*.05;for(let x=0;x<w;x+=s){cx.beginPath();cx.moveTo(x,0);cx.lineTo(x,h);cx.stroke()}for(let y=0;y<h;y+=s){cx.beginPath();cx.moveTo(0,y);cx.lineTo(w,y);cx.stroke()}
  const by=h*.55,per=w*.28,off=t*w*.35;cx.strokeStyle='#6fe0b8';cx.lineWidth=h*.007;cx.shadowColor='#6fe0b8';cx.shadowBlur=14;cx.beginPath();
  for(let x=0;x<=w;x+=2){const ph=((x+off)%per)/per;let v=0;if(ph>.40&&ph<.44)v=-.05;else if(ph>.46&&ph<.48)v=.06;else if(ph>.48&&ph<.51)v=-.28;else if(ph>.51&&ph<.54)v=.14;else if(ph>.64&&ph<.72)v=-.08*Math.sin((ph-.64)/.08*Math.PI);x?cx.lineTo(x,by+v*h):cx.moveTo(x,by)}cx.stroke();cx.shadowBlur=0;
  cx.fillStyle='#6fe0b8';cx.font=`800 ${h*.07}px Archivo,system-ui`;cx.fillText('72',w*.66,h*.2);cx.font=`600 ${h*.03}px Archivo,system-ui`;cx.fillText('BPM · sinus rhythm',w*.66,h*.25)},
 art:(t,w,h)=>{bg('#2a2a2a','#101010');const X=w*.66,Y=h*.5,R=h*.3,n=12;for(let i=0;i<n;i++){const a0=i/n*Math.PI*2+t*.3,a1=a0+Math.PI*2/n;cx.fillStyle=`hsl(${i/n*360},78%,58%)`;cx.beginPath();cx.moveTo(X,Y);cx.arc(X,Y,R,a0,a1);cx.closePath();cx.fill()}
  cx.fillStyle='#1a1a1a';cx.beginPath();cx.arc(X,Y,R*.42,0,7);cx.fill();cx.strokeStyle='#fff';cx.lineWidth=h*.006;const pa=t*.3+Math.PI/n;cx.beginPath();cx.moveTo(X+Math.cos(pa)*R*.5,Y+Math.sin(pa)*R*.5);cx.lineTo(X+Math.cos(pa+Math.PI)*R*.5,Y+Math.sin(pa+Math.PI)*R*.5);cx.stroke();
  reveal(t,w*.1,h*.3,'Complementary',`800 ${h*.06}px Archivo,system-ui`,'#fff',.4);reveal(t,w*.1,h*.38,'colours sit opposite',`500 ${h*.032}px Archivo,system-ui`,'rgba(255,255,255,.7)',1.1)}
};
S.splice(0,S.length,S[0],S2.lang,S[1],S2.law,S[2],S2.lit,S[3],S2.econ,S[4],S2.hist,S2.code,S2.med,S2.art);
const LEN=4.6,FADE=.7;
let T0=performance.now(),tPause=0,playing=true,last=0;
const sizeCv=()=>{const st=L.querySelector('#Lscst');CW=st.clientWidth;CH=st.clientHeight;cv.width=CW*DPR;cv.height=CH*DPR;cv.style.width=CW+'px';cv.style.height=CH+'px'};
const drawScene=(i,tl)=>{cx.save();S[i%S.length](tl,CW,CH);cx.restore()};
const drawClip=now=>{const t=Math.max(0,(now-T0)/1000),i=Math.floor(t/LEN),tl=t-i*LEN;cx.setTransform(DPR,0,0,DPR,0,0);cx.globalAlpha=1;drawScene(i,tl);
 if(tl>LEN-FADE){cx.globalAlpha=(tl-(LEN-FADE))/FADE;drawScene(i+1,tl-LEN);cx.globalAlpha=1}
 cx.globalAlpha=.07;const p=cx.createPattern(grain,'repeat');cx.save();cx.translate(Math.random()*160,Math.random()*160);cx.fillStyle=p;cx.fillRect(-160,-160,CW+320,CH+320);cx.restore();cx.globalAlpha=1;
 const v=cx.createRadialGradient(CW/2,CH/2,CH*.3,CW/2,CH/2,CW*.75);v.addColorStop(0,'rgba(0,0,0,0)');v.addColorStop(1,'rgba(0,0,0,.45)');cx.fillStyle=v;cx.fillRect(0,0,CW,CH)};
const loop=now=>{if(playing&&L.style.display!=='none'&&L.scrollTop<L.querySelector('#Lsc').offsetHeight+200&&now-last>28){last=now;drawClip(now)}requestAnimationFrame(loop)};
sizeCv();drawClip(performance.now());if(!RM)requestAnimationFrame(loop);

const pz=L.querySelector('[data-pz]');pz.onclick=()=>{playing=!playing;const p=!playing;L.classList.toggle('paused',p);if(p)tPause=performance.now();else T0+=performance.now()-tPause;pz.setAttribute('aria-label',p?'Play animation':'Pause animation');pz.innerHTML=p?"<svg viewBox='0 0 24 24'><path d='M7 4l13 8-13 8z' fill='#fff'/></svg>":"<svg viewBox='0 0 24 24'><path d='M8 5v14M16 5v14'/></svg>"};

/* ---------- Scroll scene: circle grows into the statement panel ---------- */
const sc=L.querySelector('#Lsc'),box=L.querySelector('#Lbox'),logo=L.querySelector('#Llogo2'),logo3=L.querySelector('#Llogo3'),hc=L.querySelector('#Lhc'),stt=L.querySelector('#Lstt'),shade=L.querySelector('#Lshade');
const fl=L.querySelector('#Lfloat'),any=L.querySelector('#Lany'),stacks=[...L.querySelectorAll('.Lstack')],pics=[...L.querySelectorAll('[data-px]')];
let tick=false;const TL0=performance.now();
const scene=()=>{const W=CW,H=CH,mob=W<760,r=sc.getBoundingClientRect(),p=cl((64-r.top)/(sc.offsetHeight-H));
 const D=mob?Math.min(W*1.05,H*.62):Math.min(W*.6,800,H*.94),ccx=mob?W*.62:W-W*.05-D/2,ccy=mob?H*.3:H/2;
 const m=mob?16:32,e=ez(cl(p/.55)),x=lp(ccx-D/2,m,e),y=lp(ccy-D/2,m*.6,e),w=lp(D,W-m*2,e),h=lp(D,H-m*1.6,e),rad=lp(D/2,14,e);
 Object.assign(box.style,{left:x+'px',top:y+'px',width:w+'px',height:h+'px',borderRadius:rad+'px'});
 cv.style.left=-x+'px';cv.style.top=-y+'px';cv.style.transformOrigin=`${ccx}px ${ccy}px`;cv.style.transform=`scale(${1.22-.22*e})`;
 const ls=D*1.12,lx=lp(ccx,x+w/2,e),ly=lp(ccy,y+h/2,e),lt=`translate(${lx-ls/2}px,${ly-ls/2}px) scale(${1+1.8*ez(cl(p/.45))})`,lo=(1-cl(p/.32))*cl((performance.now()-TL0-500)/900);[logo,logo3].forEach(g=>{g.style.width=g.style.height=ls+'px';g.style.transform=lt;g.style.opacity=lo});
 // Front copy of the logo shows only across the last headline line, so its cut edges sit in the space above and below the text
 {const ln=hc.querySelectorAll('.Lw')[2],sr=L.querySelector('#Lscst').getBoundingClientRect();if(ln){const r=ln.getBoundingClientRect(),fs=parseFloat(getComputedStyle(ln).fontSize),s=1+1.8*ez(cl(p/.45)),by=ly-ls/2,loc=Y=>(Y-by-ls/2)/s+ls/2,y1=loc(r.top-sr.top+fs*.02),y2=loc(r.bottom-sr.top+fs*.28),m=`linear-gradient(to bottom,transparent ${y1}px,#000 ${y1}px,#000 ${y2}px,transparent ${y2}px)`;logo3.style.webkitMaskImage=logo3.style.maskImage=m}}
 const hp=cl(p/.3);hc.style.opacity=1-hp;hc.style.transform=`translateY(${-90*hp}px)`;hc.style.pointerEvents=hp>.6?'none':'';
 shade.style.opacity=cl((p-.25)/.3);const sp=cl((p-.5)/.2);stt.style.opacity=sp;stt.style.transform=`translateY(calc(-50% + ${50*(1-sp)}px))`};
const frame=()=>{tick=false;const H=L.clientHeight;scene();
 if(!RM){
  const fr=fl.getBoundingClientRect();fl.style.transform=`rotate(${(fr.top-H/2)*.12}deg)`;
  stacks.forEach(s=>{const c=[...s.children];c.forEach((el,i)=>{const nx=c[i+1];if(!nx){el.style.transform='';el.style.filter='';return}
   const a=el.getBoundingClientRect(),b=nx.getBoundingClientRect(),q=cl((a.bottom-b.top)/a.height);el.style.transform=`translateY(${-90*q}px) scale(${1-.06*q})`;el.style.filter=`brightness(${1-.35*q})`})});
  pics.forEach(el=>{const r2=el.getBoundingClientRect();el.style.transform=`translateY(${(r2.top-H/2)*+el.dataset.px}px)`});
 }
 const ar=any.getBoundingClientRect(),on=ar.top<H*.55&&ar.bottom>H*.45;L.style.backgroundColor=on?'#8a1426':'#121212';
 L.querySelector('#Ln').style.background=on?'#5a0d19':'#000'};
L.addEventListener('scroll',()=>{if(!tick){tick=true;requestAnimationFrame(frame)}},{passive:true});
addEventListener('resize',()=>{sizeCv();frame();if(!playing||RM)drawClip(performance.now())});
if(document.fonts)document.fonts.ready.then(()=>drawClip(performance.now()));
frame();
const intro=()=>{scene();if(performance.now()-TL0<1500)requestAnimationFrame(intro)};requestAnimationFrame(intro);
}
