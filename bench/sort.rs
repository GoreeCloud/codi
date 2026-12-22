fn main(){let mut l:Vec<i64>=vec![];let mut x:i64=1;for _ in 0..1000000{x=(x*1103515245+12345)&2147483647;l.push(x);}
let mut c=0;for r in 0..3{let mut s=l.clone();s.sort();c+=s[500000]+s[0];l[r]=r as i64;}println!("{}",c);}
