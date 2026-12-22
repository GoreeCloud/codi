#[derive(Clone,Copy)]struct B{x:f64,y:f64,z:f64,vx:f64,vy:f64,vz:f64,m:f64}
fn main(){let mut b:Vec<B>=(0..5).map(|i|{let f=i as f64;B{x:f*3.1,y:f*f*0.7,z:0.3*f,vx:0.01*f,vy:0.3-0.05*f,vz:0.02,m:1.0/(1.0+f*9.0)}}).collect();
let dt=0.001;for _ in 0..5_000_000{for i in 0..b.len(){for j in i+1..b.len(){let dx=b[i].x-b[j].x;let dy=b[i].y-b[j].y;let dz=b[i].z-b[j].z;let d2=dx*dx+dy*dy+dz*dz+0.01;let mag=dt/(d2*d2.sqrt());let mi=b[i].m*mag;let mj=b[j].m*mag;
b[i].vx-=dx*mj;b[i].vy-=dy*mj;b[i].vz-=dz*mj;b[j].vx+=dx*mi;b[j].vy+=dy*mi;b[j].vz+=dz*mi;}}
for i in 0..b.len(){b[i].x+=dt*b[i].vx;b[i].y+=dt*b[i].vy;b[i].z+=dt*b[i].vz;}}
let mut e=0.0;for i in 0..5{let p=b[i];e+=0.5*p.m*(p.vx*p.vx+p.vy*p.vy+p.vz*p.vz);for j in i+1..5{let q=b[j];let(dx,dy,dz)=(p.x-q.x,p.y-q.y,p.z-q.z);e-=p.m*q.m/(dx*dx+dy*dy+dz*dz).sqrt();}}println!("{}",e);}
