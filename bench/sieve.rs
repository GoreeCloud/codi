fn main(){let n:usize=5_000_000;let mut total:i64=0;for _ in 0..10{let mut p=vec![true;n+1];let mut i=2;
while i*i<=n{if p[i]{let mut j=i*i;while j<=n{p[j]=false;j+=i;}}i+=1;}
for k in 2..n+1{if p[k]{total+=k as i64;}}}println!("{}",total);}
