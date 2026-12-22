from math import sqrt
class B:
    __slots__=("x","y","z","vx","vy","vz","m")
b=[]
for i in range(5):
    f=float(i);p=B();p.x=f*3.1;p.y=f*f*0.7;p.z=0.3*f;p.vx=0.01*f;p.vy=0.3-0.05*f;p.vz=0.02;p.m=1.0/(1.0+f*9.0);b.append(p)
dt=0.001
def run(steps):
    n=len(b)
    for s in range(steps):
        for i in range(n):
            p=b[i]
            for j in range(i+1,n):
                q=b[j];dx=p.x-q.x;dy=p.y-q.y;dz=p.z-q.z;d2=dx*dx+dy*dy+dz*dz+0.01;mag=dt/(d2*sqrt(d2));mi=p.m*mag;mj=q.m*mag
                p.vx-=dx*mj;p.vy-=dy*mj;p.vz-=dz*mj;q.vx+=dx*mi;q.vy+=dy*mi;q.vz+=dz*mi
        for p in b: p.x+=dt*p.vx;p.y+=dt*p.vy;p.z+=dt*p.vz
run(5000000)
e=0.0
for i in range(5):
    p=b[i];e+=0.5*p.m*(p.vx*p.vx+p.vy*p.vy+p.vz*p.vz)
    for j in range(i+1,5):
        q=b[j];dx=p.x-q.x;dy=p.y-q.y;dz=p.z-q.z;e-=p.m*q.m/sqrt(dx*dx+dy*dy+dz*dz)
print(e)
