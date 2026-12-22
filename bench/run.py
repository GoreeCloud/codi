import subprocess,time,sys,os,json
os.chdir(os.path.dirname(os.path.abspath(__file__))); o='/tmp/codi-bench'; os.makedirs(o,exist_ok=True); codi='../target/release/codi'
res={}
def sh(*a,**k): return subprocess.run(a,check=True,capture_output=True,text=True,**k)
for b in ['fib','sieve','nbody']:
    sh(codi,'build',b+'.codi','-o',f'{o}/{b}-codi'); sh(codi,'build',b+'.codi','--target','web','-o',f'{o}/{b}-web.wasm')
    sh('gcc','-O2',b+'.c','-o',f'{o}/{b}-c','-lm'); sh('rustc','-O','-C','overflow-checks=on',b+'.rs','-o',f'{o}/{b}-rs')
    sh('go','build','-o',f'{o}/{b}-go',b+'.go',env={**os.environ,'GO111MODULE':'off'})
    cmds={'Codi native':[f'{o}/{b}-codi'],'Codi web (Node)':['node',f'{o}/{b}-web.mjs'],'C (gcc -O2)':[f'{o}/{b}-c'],'Rust (-O, overflow checks on)':[f'{o}/{b}-rs'],'Go':[f'{o}/{b}-go'],'Node.js':['node',b+'.js'],'Python':['python3',b+'.py']}
    outs={}; res[b]={}
    for n,c in cmds.items():
        reps=1 if n=='Python' else 5; ts=[]
        for _ in range(reps):
            t=time.perf_counter()
            try: r=subprocess.run(c,capture_output=True,text=True,timeout=200)
            except subprocess.TimeoutExpired: r=None; ts.append(200.0); break
            ts.append(time.perf_counter()-t)
        res[b][n]=round(min(ts),3); outs[n]=r.stdout.strip() if r else 'timeout'
        print(b,n,res[b][n],outs[n],flush=True)
json.dump(res,open('results.json','w'),indent=1)
