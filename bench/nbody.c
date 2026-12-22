#include <stdio.h>
#include <math.h>
#include <stdlib.h>
typedef struct{double x,y,z,vx,vy,vz,m;}B;
int main(){int n=5;B*b=malloc(n*sizeof(B));for(int i=0;i<n;i++){double f=i;b[i]=(B){f*3.1,f*f*0.7,0.3*f,0.01*f,0.3-0.05*f,0.02,1.0/(1.0+f*9.0)};}
double dt=0.001;for(int s=0;s<5000000;s++){for(int i=0;i<n;i++)for(int j=i+1;j<n;j++){double dx=b[i].x-b[j].x,dy=b[i].y-b[j].y,dz=b[i].z-b[j].z,d2=dx*dx+dy*dy+dz*dz+0.01,mag=dt/(d2*sqrt(d2)),mi=b[i].m*mag,mj=b[j].m*mag;
b[i].vx-=dx*mj;b[i].vy-=dy*mj;b[i].vz-=dz*mj;b[j].vx+=dx*mi;b[j].vy+=dy*mi;b[j].vz+=dz*mi;}
for(int i=0;i<n;i++){b[i].x+=dt*b[i].vx;b[i].y+=dt*b[i].vy;b[i].z+=dt*b[i].vz;}}
double e=0;for(int i=0;i<n;i++){B p=b[i];e+=0.5*p.m*(p.vx*p.vx+p.vy*p.vy+p.vz*p.vz);for(int j=i+1;j<n;j++){B q=b[j];double dx=p.x-q.x,dy=p.y-q.y,dz=p.z-q.z;e-=p.m*q.m/sqrt(dx*dx+dy*dy+dz*dz);}}printf("%.17g\n",e);}
