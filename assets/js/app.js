const $=id=>document.getElementById(id),FS=2000;
const TABS=[['overview','Overview'],['generator','Data generator'],['noise','Noise model'],['algorithm','Algorithm'],['filtering','Before / after'],['metrics','Metrics'],['docs','Documentation']];
const FIGURES=window.FIGURE_LIST||[];
const inited={};
function opts(el,arr){el.innerHTML=arr.map(v=>`<option>${v}</option>`).join('')}
function math(){if(window.renderMathInElement)renderMathInElement(document.body,{delimiters:[{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false}]})}
function tab(id){TABS.forEach(([k])=>{$(k).classList.toggle('on',k===id);const b=document.querySelector(`[data-t=${k}]`);b.setAttribute('aria-selected',k===id)});location.hash=id;
 if(!inited[id]){inited[id]=1;({overview,generator,noise,algorithm,filtering,metrics}[id]||(()=>{}))()}setTimeout(()=>window.dispatchEvent(new Event('resize')),50);math()}
function overview(){const s=[['Trajectory p_ref'],['Controller'],['6-DoF + RK4'],['Clean IMU'],['Vibration + noise','vib'],['RPM dynamic notch'],['Metrics M0–M3']];
 $('pipe').innerHTML=s.map(([t,c],i)=>(i?'<span>→</span>':'')+`<div class="${c||''}">${t}</div>`).join('')}
function generator(){const N=400,t=[...Array(N)].map((_,i)=>i/N*2*Math.PI),pr=[t.map(Math.sin),t.map(v=>Math.sin(2*v)/2),t.map(v=>1+.2*Math.sin(v))];
 const p=pr.map((a,k)=>a.map((v,i)=>v+.03*Math.sin(9*t[i]+k)));plotTrajectory3D('traj3d',p,pr);
 const r=simulate({N:4000,fs:FS,seed:3}),ts=Array.from(r.t);show('motors',[0,1,2,3].map(m=>({x:ts,y:r.wm.map(w=>w[m]),name:'Motor '+(m+1),mode:'lines'})),L('Motor speeds','t (s)','ω (rad/s)'));
 const k=Object.keys(window).filter(n=>/config/i.test(n)&&typeof window[n]==='object'&&window[n]&&!(window[n] instanceof Node)&&!/^(on|local|session|performance)/i.test(n))[0];
 $('cfg').textContent=k?JSON.stringify(window[k],null,2):'assets/data/common_config.js not found'}
function noise(){opts($('nProfile'),Object.keys(PROFILES));$('nProfile').value='L3';
 $('nToggles').innerHTML=['true','vib','noise','meas'].map(k=>`<label><input type="checkbox" value="${k}" ${k!='vib'?'checked':''}> ${k}</label> `).join('');
 const col={true:C.ok,vib:C.hot,noise:C.grey,meas:C.acc},draw=()=>{const r=simulate({N:4000,fs:FS,profile:$('nProfile').value,seed:5}),ch=$('nCh').value,a=+$('nAx').value,on=[...document.querySelectorAll('#nToggles input:checked')].map(e=>e.value);
  plotTimeSeries('noiseTime',Array.from(r.t).slice(0,1000),on.map(k=>[k,r[ch][k][a].slice(0,1000),col[k]]),'Signal components (first 0.5 s)');
  plotPSD('noisePSD',FS,[['true',r[ch].true[a],C.ok],['meas',r[ch].meas[a],C.acc]],'PSD: true vs measured');
  const ps=Object.keys(PROFILES).map((p,i)=>['meas '+p,simulate({N:4000,fs:FS,profile:p,seed:5})[ch].meas[a],['#8795a1','#4db6d3','#0b6e8a','#c2410c','#7c2d12'][i]]);plotPSD('profilePSD',FS,ps,'Profiles L0–L4')};
 document.querySelectorAll('#noise select,#nToggles input').forEach(e=>e.onchange=draw);draw()}
function algorithm(){const run=()=>{const Q=+$('sQ').value,K=Math.min(3,Math.max(1,+$('sK').value)),f=+$('sF').value,r=simulate({N:4000,fs:FS,profile:'L3',seed:7,f0:f}),
  fr=Array.from({length:800},(_,i)=>i*FS/2/800),ref=new DynamicNotchBiquad(FS,Q);
  const mag=fr.map(x=>{let g=1;for(let h=1;h<=K;h++){ref.update(h*f);g*=ref.magnitude(x)}return 20*Math.log10(g+1e-9)});
  const l=L('Frequency response (one motor, nominal speed)','f (Hz)','dB');show('resp',[{x:fr,y:mag,mode:'lines',line:{color:C.acc}}],l);
  const flt=new DynamicHarmonicNotch(FS,Q,K),y=flt.process(r.gyro.meas,r.wm)[0],t=Array.from(r.t);
  plotTimeSeries('sbTime',t.slice(1000,2000),[['truth',r.gyro.true[0].slice(1000,2000),C.ok,2],['measured',r.gyro.meas[0].slice(1000,2000),C.grey],['A1',y.slice(1000,2000),C.acc,1.5]],`Time domain (${flt.count} filters)`);
  plotPSD('sbPSD',FS,[['measured',r.gyro.meas[0],C.grey],['A1',y,C.acc]],'PSD before / after')};$('run').onclick=run;run()}
function filtering(){opts($('fScn'),['hover','cruise','aggressive']);opts($('fProf'),Object.keys(PROFILES));$('fProf').value='L3';
 const f0={hover:130,cruise:150,aggressive:190},draw=()=>{const sc=$('fScn').value,r=simulate({N:4000,fs:FS,profile:$('fProf').value,seed:sc.length*11,f0:f0[sc]}),a=+$('fAx').value,
  b1=lowpass(r.gyro.meas[a],FS,60),a1=new DynamicHarmonicNotch(FS,10,3).process(r.gyro.meas,r.wm)[a],s=[1000,2000],t=Array.from(r.t).slice(...s),sl=x=>Array.from(x).slice(...s);
  plotTimeSeries('fTime',t,[['truth',sl(r.gyro.true[a]),C.ok,2],['B0 (measured)',sl(r.gyro.meas[a]),C.grey],['B1 (low-pass)',sl(b1),C.hot],['A1 (RPM notch)',sl(a1),C.acc,1.5]],'Time domain');
  plotPSD('fPSD',FS,[['B0',r.gyro.meas[a],C.grey],['B1',b1,C.hot],['A1',a1,C.acc],['truth',r.gyro.true[a],C.ok]],'PSD comparison')};
 document.querySelectorAll('#filtering select').forEach(e=>e.onchange=draw);draw()}
let rows=[],sortK=null,asc=true;
async function metrics(){await loadData();$('dataStatus').textContent='Data: '+DATA.source;rows=DATA.metrics||[];
 if(!rows.length)$('mTable').innerHTML='<tr><td>No metrics found. Run python scripts/prepare_web_data.py, or pick a metrics_all.json file: <input type="file" id="pick" accept=".json"></td></tr>',
  $('pick').onchange=e=>pickMetricsFile(e.target.files[0],()=>{rows=DATA.metrics;table();charts()});
 table();charts();$('mFilter').oninput=table;$('csv').onclick=exportCSV;
 $('figs').innerHTML=FIGURES.map(f=>`<img loading="lazy" src="assets/figures/${f}" alt="${f}">`).join('')||'<p class="note">No figures listed: run python scripts/prepare_web_data.py</p>'}
function view(){const q=$('mFilter').value.toLowerCase();let v=rows.filter(r=>!q||Object.values(r).join(' ').toLowerCase().includes(q));
 if(sortK)v=[...v].sort((a,b)=>(a[sortK]>b[sortK]?1:-1)*(asc?1:-1));return v}
function table(){if(!rows.length)return;const ks=Object.keys(rows[0]),v=view();
 $('mTable').innerHTML='<tr>'+ks.map(k=>`<th data-k="${k}">${k}${sortK===k?(asc?' ▲':' ▼'):''}</th>`).join('')+'</tr>'+v.map(r=>'<tr>'+ks.map(k=>`<td>${typeof r[k]=='number'?+r[k].toPrecision(4):r[k]}</td>`).join('')+'</tr>').join('');
 $('mTable').querySelectorAll('th').forEach(h=>h.onclick=()=>{asc=sortK===h.dataset.k?!asc:true;sortK=h.dataset.k;table()})}
function exportCSV(){const ks=Object.keys(rows[0]||{}),s=[ks.join(',')].concat(view().map(r=>ks.map(k=>JSON.stringify(r[k]??'')).join(','))).join('\n'),
 a=document.createElement('a');a.href=URL.createObjectURL(new Blob([s],{type:'text/csv'}));a.download='metrics.csv';a.click()}
function charts(){if(rows.length){const ks=Object.keys(rows[0]),x=ks.find(k=>/m2/i.test(k)),y=ks.find(k=>/m3/i.test(k)),g=ks.find(k=>/method|group|algo|filter/i.test(k));
  if(x&&y){const G={};rows.forEach(r=>{const n=g?r[g]:'all';(G[n]=G[n]||{x:[],y:[],t:[]});G[n].x.push(r[x]);G[n].y.push(r[y]);G[n].t.push(Object.values(r).slice(0,3).join(' '))});plotScatterGate('scatter',G,x,y)}
  else show('scatter',[],L('No M2/M3 columns found'))}
 const Qs=[2,5,10,20,40],Ks=[1,2,3],r=simulate({N:4000,fs:FS,profile:'L3',seed:7,f0:150}),v=a=>a.reduce((s,q)=>s+q*q,0),e0=v(r.gyro.meas[0].map((q,i)=>q-r.gyro.true[0][i]));
 plotHeatmap('heat',Qs,Ks,Ks.map(K=>Qs.map(Q=>{const y=new DynamicHarmonicNotch(FS,Q,K).process(r.gyro.meas,r.wm)[0];return 10*Math.log10(v(y.map((q,i)=>q-r.gyro.true[0][i]))/e0)})),'Residual error vs raw (Q × K)')}
window.addEventListener('DOMContentLoaded',()=>{$('tabs').innerHTML=TABS.map(([k,n])=>`<button role="tab" data-t="${k}" aria-selected="false">${n}</button>`).join('');
 $('tabs').onclick=e=>e.target.dataset.t&&tab(e.target.dataset.t);const h=location.hash.slice(1);tab(TABS.some(t=>t[0]===h)?h:'overview');loadData().then(()=>$('dataStatus').textContent='Data: '+DATA.source)});
