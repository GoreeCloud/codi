const n=5000000;let total=0;for(let r=0;r<10;r++){const p=new Uint8Array(n+1).fill(1);
for(let i=2;i*i<=n;i++)if(p[i])for(let j=i*i;j<=n;j+=i)p[j]=0;
for(let k=2;k<=n;k++)if(p[k])total+=k;}console.log(total)
