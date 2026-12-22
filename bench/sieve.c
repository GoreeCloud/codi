#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
int main(){int64_t n=5000000,total=0;for(int r=0;r<10;r++){bool*p=malloc(n+1);memset(p,1,n+1);
for(int64_t i=2;i*i<=n;i++)if(p[i])for(int64_t j=i*i;j<=n;j+=i)p[j]=false;
for(int64_t k=2;k<=n;k++)if(p[k])total+=k;free(p);}printf("%lld\n",(long long)total);}
