// The web part of the opponent: Go's own HTTP server and client.
//
//	peer web [DIR CERT]              a server that says what it understood; with a certificate it is encrypted; prints its port
//	peer visit PORT COUNT SEED [DIR] many random requests to tests/http/echo.codi over connections that are used again
//	peer speed PORT SECONDS          counts requests to /plain
package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	mrand "math/rand"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

// What both servers say about a request. It has to be the same, byte for byte.
func understood(r *http.Request, body []byte) string {
	return fmt.Sprintf("method %s\npath %x\nquery %x\nhost %s\ntest %x\nbody %x\n", r.Method, r.URL.Path, r.URL.RawQuery, r.Host, strings.Join(r.Header.Values("X-Test"), "|"), body)
}
func web(a []string) {
	l := must(net.Listen("tcp", "127.0.0.1:0"))
	fmt.Println(l.Addr().(*net.TCPAddr).Port)
	s := &http.Server{ErrorLog: nil, ReadTimeout: 10 * time.Second, Handler: http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, err := io.ReadAll(r.Body)
		if err != nil {
			http.Error(w, "bad body", 400)
			return
		}
		q := r.URL.Query()
		if n, err := strconv.Atoi(q.Get("status")); err == nil {
			w.Header().Set("X-Status", "yes")
			w.WriteHeader(n)
			return
		}
		if n, err := strconv.Atoi(q.Get("pieces")); err == nil { // Go sends this in pieces, because it does not know how long it gets.
			for i := 0; i < n; i++ {
				fmt.Fprintf(w, "piece %d;", i)
				w.(http.Flusher).Flush()
			}
			return
		}
		io.WriteString(w, understood(r, body))
	})}
	if len(a) == 2 {
		s.TLSConfig = &tls.Config{}
		check(s.ServeTLS(l, filepath.Join(a[0], a[1]+".pem"), filepath.Join(a[0], a[1]+".key")))
	}
	check(s.Serve(l))
}

func visit(port string, count int, seed int64, dir string) {
	t := &http.Transport{MaxIdleConnsPerHost: 30, DisableCompression: true}
	base := "http://127.0.0.1:" + port
	if dir != "" {
		pool := x509.NewCertPool()
		pool.AppendCertsFromPEM(must(os.ReadFile(filepath.Join(dir, "root.pem"))))
		t.TLSClientConfig = &tls.Config{RootCAs: pool}
		base = "https://localhost:" + port
	}
	client := &http.Client{Transport: t, Timeout: 200 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	var bad, calls, slowest atomic.Int64
	var wg sync.WaitGroup
	next := make(chan int)
	dial := (&net.Dialer{}).DialContext
	t.DialContext = func(c context.Context, n, a string) (net.Conn, error) { calls.Add(1); return dial(c, n, a) }
	one := func(r *mrand.Rand) string {
		some := func(n int, from string) string {
			b := make([]byte, r.Intn(n))
			for i := range b {
				b[i] = from[r.Intn(len(from))]
			}
			return string(b)
		}
		method := []string{"GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"}[r.Intn(7)]
		path := "/echo/" + some(30, "abc XYZ0-9_.~é&=+$,;:@\"<>{}|^`'()*!")
		for strings.Contains(path, "/.") {
			path = strings.ReplaceAll(path, "/.", "/")
		}
		query := url.Values{"a": {some(20, "abc &=+%?é\n")}}.Encode()
		var body []byte
		var send io.Reader
		if method != "GET" && method != "HEAD" && method != "OPTIONS" {
			body = make([]byte, []int{0, 1, 10, 5000, 70000, 300000}[r.Intn(6)])
			r.Read(body)
			send = bytes.NewReader(body)
			if r.Intn(2) == 0 {
				send = struct{ io.Reader }{send} // Go does not see how long it is, so it sends pieces.
			}
		}
		u := must(url.Parse(base))
		u.Path, u.RawQuery = path, query
		q := must(http.NewRequest(method, u.String(), send))
		test := strings.TrimSpace(some(40, "abc,;=\"\té"))
		q.Header.Set("X-Test", test)
		if r.Intn(8) == 0 {
			q.Close = true
		}
		start := time.Now()
		defer func() {
			for took := time.Since(start).Milliseconds(); ; {
				if old := slowest.Load(); took <= old || slowest.CompareAndSwap(old, took) {
					return
				}
			}
		}()
		a, err := client.Do(q)
		if err != nil {
			return err.Error()
		}
		defer a.Body.Close()
		got, err := io.ReadAll(a.Body)
		want := fmt.Sprintf("method %s\npath %x\nquery %x\nhost %s\ntest %x\nbody %x\n", method, path, query, u.Host, test, body)
		if method == "HEAD" {
			if len(got) != 0 || a.ContentLength != int64(len(want)) {
				return fmt.Sprintf("HEAD: %d bytes, length %d", len(got), a.ContentLength)
			}
			return ""
		}
		if err != nil || a.StatusCode != 200 || string(got) != want {
			return fmt.Sprintf("%s %q: %v %d\nwanted %.300s\ngot    %.300s", method, u.String(), err, a.StatusCode, want, got)
		}
		return ""
	}
	for w := 0; w < 24; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range next {
				if why := one(mrand.New(mrand.NewSource(seed*1000003 + int64(i)))); why != "" && bad.Add(1) < 4 {
					fmt.Println(why)
				}
			}
		}()
	}
	for i := 0; i < count; i++ {
		next <- i
	}
	close(next)
	wg.Wait()
	fmt.Printf("wrong: %d, slowest: %d ms, connections: %d\n", bad.Load(), slowest.Load(), calls.Load())
}

func speed(port string, seconds int) {
	t := &http.Transport{MaxIdleConnsPerHost: 30}
	var n atomic.Int64
	end := time.Now().Add(time.Duration(seconds) * time.Second)
	var wg sync.WaitGroup
	for w := 0; w < 16; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for time.Now().Before(end) {
				r, err := (&http.Client{Transport: t}).Get("http://127.0.0.1:" + port + "/plain")
				if err == nil {
					io.Copy(io.Discard, r.Body)
					r.Body.Close()
					n.Add(1)
				}
			}
		}()
	}
	wg.Wait()
	fmt.Println(n.Load() / int64(seconds))
}
