class DynamicNotchBiquad{
 constructor(fs,Q=10){this.fs=fs;this.Q=Q;this.z1=0;this.z2=0;this.b=[1,0,1];this.a=[0,0];this.update(100)}
 update(f0){f0=Math.min(Math.max(f0,1),this.fs*.45);const w=2*Math.PI*f0/this.fs,c=Math.cos(w),r=Math.exp(-Math.PI*f0/(this.Q*this.fs)),
  g=(1-2*r*c+r*r)/(2-2*c);this.b=[g,-2*c*g,g];this.a=[-2*r*c,r*r]}
 processSample(x){const y=this.b[0]*x+this.z1;this.z1=this.b[1]*x-this.a[0]*y+this.z2;this.z2=this.b[2]*x-this.a[1]*y;return y}
 process(x,f0){return Float64Array.from(x,v=>this.processSample(v))}
 magnitude(f){const w=2*Math.PI*f/this.fs,e=(k)=>[Math.cos(k*w),-Math.sin(k*w)],
  s=(c)=>{let re=0,im=0;c.forEach(([k,v])=>{const[a,b]=e(k);re+=v*a;im+=v*b});return Math.hypot(re,im)};
  return s([[0,this.b[0]],[1,this.b[1]],[2,this.b[2]]])/s([[0,1],[1,this.a[0]],[2,this.a[1]]])}}
class DynamicHarmonicNotch{ // 4 motors x K harmonics x 3 axes (K=3 -> 36 filters)
 constructor(fs,Q=10,K=3){this.fs=fs;this.K=K;this.f=[0,1,2].map(()=>Array.from({length:4*K},()=>new DynamicNotchBiquad(fs,Q)))}
 get count(){return this.f.length*this.f[0].length}
 // x: [3][N] axes, wm: [N][4] rad/s -> [3][N]
 process(x,wm){const N=wm.length;return x.map((sig,a)=>{const out=new Float64Array(N),F=this.f[a];
  for(let i=0;i<N;i++){let v=sig[i];for(let m=0;m<4;m++)for(let h=0;h<this.K;h++){const q=F[m*this.K+h];q.update((h+1)*wm[i][m]/(2*Math.PI));v=q.processSample(v)}out[i]=v}return out})}}
// B1: static low-pass baseline (cascade of two one-pole sections)
function lowpass(x,fs,fc=60){const a=1-Math.exp(-2*Math.PI*fc/fs);let s1=0,s2=0;return Float64Array.from(x,v=>(s1+=a*(v-s1),s2+=a*(s1-s2),s2))}
