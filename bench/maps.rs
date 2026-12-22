use std::collections::HashMap;
fn main(){let mut c:HashMap<i64,i64>=HashMap::new();let mut x:i64=1;for _ in 0..3000000{x=(x*1103515245+12345)&2147483647;*c.entry(x>>12).or_insert(0)+=1;}
let mut w:HashMap<String,i64>=HashMap::new();for _ in 0..1000000{x=(x*1103515245+12345)&2147483647;*w.entry(format!("word{}",(x>>8)%50000)).or_insert(0)+=1;}
let t:i64=c.values().chain(w.values()).map(|v|v*v).sum();println!("{} {} {}",c.len(),w.len(),t);}
