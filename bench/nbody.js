const b=[];for(let f=0;f<5;f++)b.push({x:f*3.1,y:f*f*0.7,z:0.3*f,vx:0.01*f,vy:0.3-0.05*f,vz:0.02,m:1.0/(1.0+f*9.0)});
const dt=0.001;for(let s=0;s<5000000;s++){for(let i=0;i<b.length;i++)for(let j=i+1;j<b.length;j++){const p=b[i],q=b[j],dx=p.x-q.x,dy=p.y-q.y,dz=p.z-q.z,d2=dx*dx+dy*dy+dz*dz+0.01,mag=dt/(d2*Math.sqrt(d2)),mi=p.m*mag,mj=q.m*mag;p.vx-=dx*mj;p.vy-=dy*mj;p.vz-=dz*mj;q.vx+=dx*mi;q.vy+=dy*mi;q.vz+=dz*mi;}
for(const p of b){p.x+=dt*p.vx;p.y+=dt*p.vy;p.z+=dt*p.vz;}}
let e=0;for(let i=0;i<5;i++){const p=b[i];e+=0.5*p.m*(p.vx*p.vx+p.vy*p.vy+p.vz*p.vz);for(let j=i+1;j<5;j++){const q=b[j],dx=p.x-q.x,dy=p.y-q.y,dz=p.z-q.z;e-=p.m*q.m/Math.sqrt(dx*dx+dy*dy+dz*dz);}}console.log(e)
