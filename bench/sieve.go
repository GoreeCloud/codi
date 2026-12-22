package main
import "fmt"
func main(){ n:=5000000; var total int64; for r:=0;r<10;r++{ p:=make([]bool,n+1); for i:=range p {p[i]=true}
for i:=2;i*i<=n;i++ { if p[i] { for j:=i*i;j<=n;j+=i { p[j]=false } } }
for k:=2;k<=n;k++ { if p[k] { total+=int64(k) } } }
fmt.Println(total)}
