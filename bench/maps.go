package main
import ("fmt";"strconv")
func main(){ c:=map[int64]int64{}; var x int64=1; for i:=0;i<3000000;i++{x=(x*1103515245+12345)&2147483647;c[x>>12]++}
w:=map[string]int64{}; for i:=0;i<1000000;i++{x=(x*1103515245+12345)&2147483647;w["word"+strconv.FormatInt((x>>8)%50000,10)]++}
var t int64; for _,v:=range c{t+=v*v}; for _,v:=range w{t+=v*v}; fmt.Println(len(c),len(w),t)}
