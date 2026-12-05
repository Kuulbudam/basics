// ======================================================================
// lava.js
// "Lava lamp" surfaces: soft blobs of liquid that rise, sink, stretch toward
// each other, merge and pinch apart. Used instead of gradients on feature
// cards, the video card, small brand tiles, the avatar, the sign-in screen
// and the streak banner.
//
// How: each surface gets a <canvas> behind its content. Every blob adds to a
// shared field (metaballs); where the field is strong enough the pixel is
// liquid, shaded brighter where it is thicker. Drawn close to the screen's
// real resolution within a pixel budget, only while on screen, ~25 times a
// second. Colours come from the surface's --lb / --l1..--l3 CSS variables
// (see css/components.css "Lava lamp surfaces"). When the theme changes the
// colours glide to the new ones over about half a second.
// ======================================================================
(()=>{
const SEL='.card.streak,.card.hero,.vid,.sbx-create .tile,.sbx-av,.sqb,#login,.Lpic-a';
const SMALL='.sbx-create .tile,.sbx-av,.sqb';
const RM=matchMedia('(prefers-reduced-motion: reduce)').matches;
const probe=document.createElement('i');probe.style.cssText='position:absolute;width:0;height:0;visibility:hidden';
const rgb=(host,v)=>{host.appendChild(probe);probe.style.color=`var(${v})`;const s=getComputedStyle(probe).color,m=(s.match(/-?[\d.]+/g)||[0,0,0]).slice(0,3).map(Number);probe.remove();return /^color\(/.test(s)?m.map(v=>v*255):m};
const L=[];let seed=1;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
const add=el=>{if(el.querySelector(':scope>.lava'))return;const small=el.matches(SMALL);el.classList.add('has-lava');
 el.insertAdjacentHTML('afterbegin',"<div class='lava' aria-hidden='true'><canvas></canvas></div>");
 const cv=el.querySelector(':scope>.lava>canvas'),n=small?4:el.id==='login'?7:8,B=[];
 for(let i=0;i<n;i++)B.push({x:.1+rnd()*.8,r:small?.2+rnd()*.1:.09+rnd()*.09,sp:.05+rnd()*.07,ph:rnd()*6.3,sx:.15+rnd()*.25,px:rnd()*6.3,amp:.45+rnd()*.25,c:i%3});
 L.push({el,cv,ctx:cv.getContext('2d'),B,small,col:null,age:0})};
const scan=()=>document.querySelectorAll(SEL).forEach(add);
scan();let q=0;new MutationObserver(()=>{if(!q){q=1;requestAnimationFrame(()=>{q=0;scan()})}}).observe(document.body,{childList:true,subtree:true});
const sm=(a,b,x)=>{const t=Math.min(1,Math.max(0,(x-a)/(b-a)));return t*t*(3-2*t)};
const draw=(o,t)=>{const r=o.el.getBoundingClientRect();if(!r.width||r.bottom<0||r.top>innerHeight||r.right<0||r.left>innerWidth)return;
 // Draw close to the screen's real resolution, within a per-lamp pixel budget
 const dpr=Math.min(devicePixelRatio||1,2),BUD=o.small?6000:(o.el.id==='login'?70000:95000),k=Math.min(dpr,Math.sqrt(BUD/(r.width*r.height))),W=Math.max(16,Math.round(r.width*k)),H=Math.max(12,Math.round(r.height*k));
 if(!o.img||o.cv.width!==W||o.cv.height!==H){o.cv.width=W;o.cv.height=H;o.img=o.ctx.createImageData(W,H)}
 // Colours ease toward the current theme so an accent change flows in, not snaps
 if(!o.tgt||o.age++%90===0)o.tgt=['--l1','--l2','--l3'].map(v=>rgb(o.el,v));
 if(!o.col)o.col=o.tgt.map(c=>c.slice());else o.col.forEach((c,i)=>c.forEach((v,j)=>c[j]=v+(o.tgt[i][j]-v)*.16));
 const S=Math.max(Math.min(W,H),Math.sqrt(W*H)*.78),bl=o.B.map(b=>({x:(b.x+Math.sin(t*b.sp*1.3+b.px)*b.sx*.35)*W,y:(.5+Math.sin(t*b.sp+b.ph)*b.amp+Math.sin(t*b.sp*2.7+b.px)*.06)*H,r:b.r*S*(1+.12*Math.sin(t*.4+b.ph)),c:o.col[b.c]}));
 const d=o.img.data,n=bl.length,BX=new Float32Array(n),BY=new Float32Array(n),BR=new Float32Array(n),C0=new Float32Array(n),C1=new Float32Array(n),C2=new Float32Array(n);
 bl.forEach((b,i)=>{BX[i]=b.x;BY[i]=b.y;BR[i]=b.r*b.r;C0[i]=b.c[0];C1[i]=b.c[1];C2[i]=b.c[2]});let p=0;
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){let f=0,cr=0,cg=0,cb=0;
  for(let i=0;i<n;i++){const dx=x-BX[i],dy=y-BY[i],w=BR[i]/(dx*dx+dy*dy+.01);f+=w;cr+=w*C0[i];cg+=w*C1[i];cb+=w*C2[i]}
  const a=sm(.955,1.03,f);if(a<=0){d[p+3]=0;p+=4;continue}
  const sh=.78+.42*sm(1.02,2.6,f)+.12*(1-sm(1,1.12,f));d[p]=Math.min(255,cr/f*sh);d[p+1]=Math.min(255,cg/f*sh);d[p+2]=Math.min(255,cb/f*sh);d[p+3]=a*255;p+=4}
 o.ctx.putImageData(o.img,0,0)};
let last=0;const loop=now=>{if(now-last>40){last=now;const t=now/1000;for(const o of L)if(o.el.isConnected)draw(o,RM?0:t)}if(!RM||!last)requestAnimationFrame(loop)};
requestAnimationFrame(loop);
// Re-read colours at once when the theme or accent changes
window.lavaRefresh=()=>{for(const o of L)o.tgt=null};
// Drop lamps whose elements were removed by a re-render
setInterval(()=>{for(let i=L.length-1;i>=0;i--)if(!L[i].el.isConnected)L.splice(i,1)},2000);
})();
