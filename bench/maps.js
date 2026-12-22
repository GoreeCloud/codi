const c=new Map();let y=1;
// Math.imul keeps the low 32 bits, which is all this generator needs.
const step=(a)=>(Math.imul(a,1103515245)+12345)&2147483647;
for(let i=0;i<3000000;i++){y=step(y);const k=y>>12;c.set(k,(c.get(k)??0)+1);}
const w=new Map();for(let i=0;i<1000000;i++){y=step(y);const k='word'+(y>>8)%50000;w.set(k,(w.get(k)??0)+1);}
let t=0;for(const v of c.values())t+=v*v;for(const v of w.values())t+=v*v;console.log(c.size,w.size,t);
