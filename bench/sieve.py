n=5000000;total=0
for r in range(10):
    p=[True]*(n+1);i=2
    while i*i<=n:
        if p[i]:
            j=i*i
            while j<=n: p[j]=False;j+=i
        i+=1
    for k in range(2,n+1):
        if p[k]: total+=k
print(total)
