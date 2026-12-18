function mulberry32(a){return function(){a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
function randn(r){return Math.sqrt(-2*Math.log(1-r()))*Math.cos(2*Math.PI*r())}
const PROFILES={L0:{vib:0,noise:0},L1:{vib:.25,noise:.5},L2:{vib:.5,noise:1},L3:{vib:1,noise:1.5},L4:{vib:2,noise:2}};
const AMP={gyro:{vib:.25,noise:.02,gain:[1,1,.6]},acc:{vib:3,noise:.15,gain:[.8,.8,1]}};
// motor speeds (rad/s): hover speed + slow per-motor modulation, shape [N][4]
function motorSpeeds(N,fs,fHz,rng){const ph=[0,1,2,3].map(()=>rng()*6.28);
 return Array.from({length:N},(_,i)=>{const t=i/fs;return ph.map((p,m)=>2*Math.PI*fHz*(1+.04*Math.sin(2*Math.PI*.4*t+p)+.01*(m-1.5)))})}
// harmonic vibration of one axis: wm [N][4] -> Float64Array(N)
function motorVibration(wm,fs,amp,gain,H,rng){const N=wm.length,out=new Float64Array(N);
 for(let m=0;m<4;m++){const ph=[];for(let h=0;h<H;h++)ph.push(rng()*6.28);let phi=0;
  for(let i=0;i<N;i++){phi+=wm[i][m]/fs;for(let h=1;h<=H;h++)out[i]+=amp*gain/h*Math.sin(h*phi+ph[h-1])}}
 return out}
// simulate gyro+acc: returns {t,wm,gyro:{true,vib,noise,meas}[axis],acc:{...}}
function simulate(o){const{N=4000,fs=2000,profile='L2',seed=1,f0=150}=o,P=PROFILES[profile],rng=mulberry32(seed);
 const wm=motorSpeeds(N,fs,f0,rng),t=Float64Array.from({length:N},(_,i)=>i/fs),res={t,wm,fs,N};
 for(const ch of['gyro','acc']){const A=AMP[ch];res[ch]={true:[],vib:[],noise:[],meas:[]};
  for(let a=0;a<3;a++){const tr=t.map(x=>(ch==='gyro'?.8:2)*Math.sin(2*Math.PI*(.3+.2*a)*x)),
   v=motorVibration(wm,fs,A.vib*P.vib,A.gain[a],3,rng),n=t.map(()=>A.noise*P.noise*randn(rng)),
   m=t.map((_,i)=>tr[i]+v[i]+n[i]);res[ch].true.push(tr);res[ch].vib.push(v);res[ch].noise.push(n);res[ch].meas.push(m)}}
 return res}
