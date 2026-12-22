c={};x=1
for i in range(3000000):
    x=(x*1103515245+12345)&2147483647;k=x>>12;c[k]=c.get(k,0)+1
w={}
for i in range(1000000):
    x=(x*1103515245+12345)&2147483647;k=f"word{(x>>8)%50000}";w[k]=w.get(k,0)+1
print(len(c),len(w),sum(v*v for v in c.values())+sum(v*v for v in w.values()))
