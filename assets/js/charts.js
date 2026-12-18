const C={acc:'#0b6e8a',hot:'#c2410c',grey:'#8795a1',ok:'#2f8f5b'};
const L=(t,x,y)=>({title:{text:t,font:{size:14}},margin:{l:55,r:15,t:40,b:45},xaxis:{title:x},yaxis:{title:y},paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{color:getComputedStyle(document.body).color,size:12},legend:{orientation:'h',y:-.25}});
const show=(id,d,l)=>Plotly.react(id,d,l,{responsive:true,displaylogo:false});
function plotTimeSeries(id,t,traces,title,yl='amplitude'){show(id,traces.map(([n,y,c,w])=>({x:t,y:Array.from(y),name:n,mode:'lines',line:{color:c,width:w||1}})),L(title,'t (s)',yl))}
function fft(re,im){const n=re.length;for(let i=1,j=0;i<n;i++){let b=n>>1;for(;j&b;b>>=1)j^=b;j^=b;if(i<j){[re[i],re[j]]=[re[j],re[i]];[im[i],im[j]]=[im[j],im[i]]}}
 for(let len=2;len<=n;len<<=1){const a=-2*Math.PI/len;for(let i=0;i<n;i+=len)for(let k=0;k<len/2;k++){const c=Math.cos(a*k),s=Math.sin(a*k),u=i+k,v=u+len/2,
  tr=re[v]*c-im[v]*s,ti=re[v]*s+im[v]*c;re[v]=re[u]-tr;im[v]=im[u]-ti;re[u]+=tr;im[u]+=ti}}}
function welch(x,fs,nper=1024){const w=Float64Array.from({length:nper},(_,i)=>.5-.5*Math.cos(2*Math.PI*i/nper)),U=w.reduce((s,v)=>s+v*v,0),P=new Float64Array(nper/2+1);let K=0;
 for(let s=0;s+nper<=x.length;s+=nper/2,K++){const re=Float64Array.from({length:nper},(_,i)=>x[s+i]*w[i]),im=new Float64Array(nper);fft(re,im);for(let k=0;k<=nper/2;k++)P[k]+=(re[k]**2+im[k]**2)/(fs*U)}
 return{f:Array.from(P,(_,k)=>k*fs/nper),p:Array.from(P,v=>v/Math.max(K,1))}}
function plotPSD(id,fs,series,title){const sh=[{type:'rect',x0:0,x1:80,y0:0,y1:1,yref:'paper',fillcolor:'rgba(11,110,138,.08)',line:{width:0}},{type:'rect',x0:100,x1:900,y0:0,y1:1,yref:'paper',fillcolor:'rgba(194,65,12,.07)',line:{width:0}}];
 const l=L(title,'f (Hz)','PSD');l.yaxis.type='log';l.shapes=sh;show(id,series.map(([n,x,c])=>{const{f,p}=welch(x,fs);return{x:f,y:p.map(v=>v+1e-14),name:n,mode:'lines',line:{color:c,width:1.2}}}),l)}
function plotTrajectory3D(id,p,pr){const l=L('Trajectory (3D)');l.scene={xaxis:{title:'x'},yaxis:{title:'y'},zaxis:{title:'z'}};l.margin={l:0,r:0,t:40,b:0};
 show(id,[{type:'scatter3d',mode:'lines',x:pr[0],y:pr[1],z:pr[2],name:'p_ref',line:{color:C.grey,dash:'dash',width:3}},{type:'scatter3d',mode:'lines',x:p[0],y:p[1],z:p[2],name:'p',line:{color:C.acc,width:4}}],l)}
function plotScatterGate(id,groups,xl,yl,gate){const l=L('M2 vs M3',xl,yl),cols=[C.grey,C.hot,C.ok,C.acc];l.shapes=[];
 if(gate&&gate[0]!=null)l.shapes.push({type:'line',x0:gate[0],x1:gate[0],y0:0,y1:1,yref:'paper',line:{color:C.hot,dash:'dot'}});
 if(gate&&gate[1]!=null)l.shapes.push({type:'line',y0:gate[1],y1:gate[1],x0:0,x1:1,xref:'paper',line:{color:C.hot,dash:'dot'}});
 show(id,Object.entries(groups).map(([k,v],i)=>({x:v.x,y:v.y,text:v.t,name:k,mode:'markers',marker:{color:cols[i%4],size:7}})),l)}
function plotHeatmap(id,x,y,z,title){const l=L(title,'Q','K (harmonics)');l.yaxis.dtick=1;show(id,[{type:'heatmap',x,y,z,colorscale:'Viridis',colorbar:{title:'dB'}}],l)}
