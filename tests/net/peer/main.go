// The other side for tests/tls.py, with Go's own implementation of TLS, which shares no code with OpenSSL.
//
//	peer certs DIR                 makes certificates, good and bad
//	peer serve DIR CERT HOW        a server that says "hello" after it got a line; prints its port
//	peer ask PORT DIR HOW          calls a server on this computer, sends a line and prints what comes back
//	peer talk PORT DIR COUNT SEED [polite]  has random conversations with tests/net/service.codi; half of the callers are rude
//	peer meddle PORT AT            passes data on to PORT, and changes one byte that comes back at position AT
package main

import (
	"bufio"
	"bytes"
	"crypto"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/rsa"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"fmt"
	"io"
	"math/big"
	mrand "math/rand"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"sync/atomic"
	"time"
)

func must[T any](v T, err error) T { check(err); return v }
func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "peer:", err)
		os.Exit(3)
	}
}

type pair struct {
	cert *x509.Certificate
	key  crypto.Signer
}

var serial int64 = 1000

func newKey() crypto.Signer { return must(ecdsa.GenerateKey(elliptic.P256(), rand.Reader)) }

// Makes a certificate for `key`, signed by `by`, or by itself.
func sign(t x509.Certificate, key crypto.Signer, by *pair) pair {
	serial++
	t.SerialNumber = big.NewInt(serial)
	if t.NotBefore.IsZero() {
		t.NotBefore = time.Now().Add(-time.Hour)
	}
	if t.NotAfter.IsZero() {
		t.NotAfter = time.Now().Add(24 * time.Hour)
	}
	t.BasicConstraintsValid = true
	if t.IsCA {
		t.KeyUsage = x509.KeyUsageCertSign | x509.KeyUsageCRLSign
	} else if t.KeyUsage == 0 {
		t.KeyUsage = x509.KeyUsageDigitalSignature
	}
	parent, with := &t, key
	if by != nil {
		parent, with = by.cert, by.key
	}
	return pair{must(x509.ParseCertificate(must(x509.CreateCertificate(rand.Reader, &t, parent, key.Public(), with)))), key}
}
func write(dir, name string, key crypto.Signer, chain ...*x509.Certificate) {
	var b []byte
	for _, c := range chain {
		b = append(b, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: c.Raw})...)
	}
	check(os.WriteFile(filepath.Join(dir, name+".pem"), b, 0o600))
	if key != nil {
		k := pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: must(x509.MarshalPKCS8PrivateKey(key))})
		check(os.WriteFile(filepath.Join(dir, name+".key"), k, 0o600))
	}
}
func name(s string) pkix.Name { return pkix.Name{CommonName: s} }

func certs(dir string) {
	home := []net.IP{net.IPv4(127, 0, 0, 1), net.IPv6loopback}
	server := []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
	root := sign(x509.Certificate{Subject: name("Test Root"), IsCA: true}, newKey(), nil)
	write(dir, "root", nil, root.cert)
	middle := sign(x509.Certificate{Subject: name("Test Middle"), IsCA: true, MaxPathLenZero: true}, newKey(), &root)
	leaf := func(file string, t x509.Certificate, by pair, more ...*x509.Certificate) pair {
		if t.Subject.CommonName == "" {
			t.Subject = name("Test " + file)
		}
		if t.ExtKeyUsage == nil {
			t.ExtKeyUsage = server
		}
		p := sign(t, newKey(), &by)
		write(dir, file, p.key, append([]*x509.Certificate{p.cert}, more...)...)
		return p
	}
	good := x509.Certificate{DNSNames: []string{"localhost"}, IPAddresses: home}
	first := leaf("good", good, middle, middle.cert)
	leaf("direct", good, root)
	big := must(rsa.GenerateKey(rand.Reader, 2048))
	p := sign(x509.Certificate{Subject: name("Test RSA"), DNSNames: good.DNSNames, IPAddresses: home, ExtKeyUsage: server, KeyUsage: x509.KeyUsageDigitalSignature | x509.KeyUsageKeyEncipherment}, big, &root)
	write(dir, "rsa", big, p.cert)

	leaf("no-middle", good, middle)
	t := good
	t.NotBefore, t.NotAfter = time.Now().Add(-48*time.Hour), time.Now().Add(-time.Minute)
	leaf("expired", t, root)
	t = good
	t.NotBefore, t.NotAfter = time.Now().Add(time.Hour), time.Now().Add(48*time.Hour)
	leaf("not-yet", t, root)
	leaf("other-name", x509.Certificate{DNSNames: []string{"example.com", "localhost.example.com", "xlocalhost"}, IPAddresses: []net.IP{net.IPv4(127, 0, 0, 2)}}, root)
	leaf("wildcard", x509.Certificate{DNSNames: []string{"*.localhost", "local*", "*host", "*"}}, root)
	leaf("dots-wildcard", x509.Certificate{DNSNames: []string{"*.test.localhost"}}, root)
	leaf("dots-capitals", x509.Certificate{DNSNames: []string{"API.Test.localhost"}}, root)
	leaf("dots-too-wide", x509.Certificate{DNSNames: []string{"*.localhost", "*.*.localhost", "*"}}, root)
	leaf("dots-part", x509.Certificate{DNSNames: []string{"a*.test.localhost", "*i.test.localhost", "a*i.test.localhost", "api.*.localhost"}}, root)
	leaf("dots-longer", x509.Certificate{DNSNames: []string{"api.test.localhost.example.com", "x.api.test.localhost", "test.localhost"}}, root)
	leaf("only-subject", x509.Certificate{Subject: name("localhost")}, root)
	leaf("address-as-name", x509.Certificate{DNSNames: []string{"127.0.0.1"}}, root)
	stranger := sign(x509.Certificate{Subject: name("Test Root"), IsCA: true}, newKey(), nil)
	leaf("stranger", good, stranger, stranger.cert)
	self := sign(x509.Certificate{Subject: name("Test self"), DNSNames: good.DNSNames, IPAddresses: home, ExtKeyUsage: server}, newKey(), nil)
	write(dir, "self", self.key, self.cert)
	leaf("signed-by-leaf", good, first, first.cert, middle.cert)
	leaf("for-clients", x509.Certificate{DNSNames: good.DNSNames, IPAddresses: home, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}}, root)
	deep := sign(x509.Certificate{Subject: name("Test Too Deep"), IsCA: true}, newKey(), &middle)
	leaf("too-deep", good, deep, deep.cert, middle.cert)
	narrow := sign(x509.Certificate{Subject: name("Test Narrow"), IsCA: true, PermittedDNSDomainsCritical: true, PermittedDNSDomains: []string{"example.com"}}, newKey(), &root)
	leaf("outside-limits", x509.Certificate{DNSNames: good.DNSNames}, narrow, narrow.cert)
	small, err := rsa.GenerateKey(rand.Reader, 1024)
	if err == nil {
		p = sign(x509.Certificate{Subject: name("Test weak"), DNSNames: good.DNSNames, IPAddresses: home, ExtKeyUsage: server}, small, &root)
		write(dir, "weak-key", small, p.cert)
	}
	// The good certificate with one bit of its signature changed.
	raw := append([]byte{}, p0(dir, "direct")...)
	raw[len(raw)-3] ^= 1
	check(os.WriteFile(filepath.Join(dir, "forged.pem"), pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}), 0o600))
	check(os.WriteFile(filepath.Join(dir, "forged.key"), must(os.ReadFile(filepath.Join(dir, "direct.key"))), 0o600))
}
func p0(dir, n string) []byte {
	b, _ := pem.Decode(must(os.ReadFile(filepath.Join(dir, n+".pem"))))
	return b.Bytes
}

func kind(how string, c *tls.Config) {
	c.MinVersion, c.MaxVersion = tls.VersionTLS12, tls.VersionTLS13
	switch how {
	case "tls10":
		c.MinVersion, c.MaxVersion = tls.VersionTLS10, tls.VersionTLS10
	case "tls11":
		c.MinVersion, c.MaxVersion = tls.VersionTLS10, tls.VersionTLS11
	case "tls12":
		c.MaxVersion = tls.VersionTLS12
	case "tls13":
		c.MinVersion = tls.VersionTLS13
	case "rsa-exchange":
		c.MaxVersion, c.CipherSuites = tls.VersionTLS12, []uint16{tls.TLS_RSA_WITH_AES_128_GCM_SHA256}
	case "cbc":
		c.MaxVersion, c.CipherSuites = tls.VersionTLS12, []uint16{tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA, tls.TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA}
	}
}
func serve(dir, cert, how string) {
	c := &tls.Config{Certificates: []tls.Certificate{must(tls.LoadX509KeyPair(filepath.Join(dir, cert+".pem"), filepath.Join(dir, cert+".key")))}}
	kind(how, c)
	l := must(net.Listen("tcp", "127.0.0.1:0"))
	fmt.Println(l.Addr().(*net.TCPAddr).Port)
	for {
		raw := must(l.Accept())
		go func() {
			defer raw.Close()
			s := tls.Server(raw, c)
			line, err := bufio.NewReader(s).ReadString('\n')
			if err != nil {
				fmt.Println("no")
				return
			}
			st := s.ConnectionState()
			fmt.Printf("got %q %s %s %q\n", line, tls.VersionName(st.Version), tls.CipherSuiteName(st.CipherSuite), st.ServerName)
			fmt.Fprint(s, "hello\n")
			if how == "cut" {
				raw.Close()
				return
			}
			s.Close()
		}()
	}
}
func ask(port, dir, how string) {
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(must(os.ReadFile(filepath.Join(dir, "root.pem"))))
	c := &tls.Config{RootCAs: pool, ServerName: "localhost"}
	kind(how, c)
	if how == "again12" || how == "again13" { // A second visit, by somebody who would like to go on where the first one ended.
		c.ClientSessionCache = tls.NewLRUClientSessionCache(5)
		if how == "again12" {
			c.MaxVersion = tls.VersionTLS12
		}
		s := must(tls.Dial("tcp", "127.0.0.1:"+port, c))
		fmt.Fprint(s, "say first\n")
		s.CloseWrite()
		io.ReadAll(s)
		s.Close()
	}
	s, err := tls.Dial("tcp", "127.0.0.1:"+port, c)
	if err != nil {
		fmt.Println("refused:", err)
		return
	}
	fmt.Fprint(s, "say hi\n")
	if how == "cut" {
		io.ReadFull(s, make([]byte, 3)) // Closing with something unread would be a reset.
		s.NetConn().Close()
		return
	}
	s.CloseWrite()
	b, err := io.ReadAll(s)
	st := s.ConnectionState()
	fmt.Printf("%q %v %s %s resumed %v\n", b, err, tls.VersionName(st.Version), tls.CipherSuiteName(st.CipherSuite), st.DidResume)
}

// One random conversation. Gives what was wrong.
func conversation(port string, c *tls.Config, r *mrand.Rand, rude bool) string {
	raw, err := net.Dial("tcp", "127.0.0.1:"+port)
	if err != nil {
		return err.Error()
	}
	defer raw.Close()
	raw.SetDeadline(time.Now().Add(60 * time.Second))
	if rude && r.Intn(4) == 0 {
		junk := make([]byte, r.Intn(3000))
		r.Read(junk)
		raw.Write(junk)
		return ""
	}
	c = c.Clone()
	if r.Intn(3) == 0 {
		c.MaxVersion = tls.VersionTLS12
	}
	s := tls.Client(raw, c)
	if rude && r.Intn(4) == 0 {
		go func() { time.Sleep(time.Duration(r.Intn(3)) * time.Millisecond); raw.Close() }()
		s.Handshake()
		return ""
	}
	if err := s.Handshake(); err != nil {
		return "handshake: " + err.Error()
	}
	var say, want []byte
	for i := []int{0, 1, 2, 5, 20}[r.Intn(5)]; i > 0; i-- {
		switch k := r.Intn(10); {
		case k < 4:
			t := make([]byte, r.Intn(190))
			for j := range t {
				t[j] = "abc xyz{}\t\xff\x00"[r.Intn(12)]
			}
			say, want = append(append(append(say, "say "...), t...), '\n'), append(append(want, t...), '\n')
		case k < 8:
			t := make([]byte, []int{0, 1, 5, 4095, 16384, 70000}[r.Intn(6)])
			r.Read(t)
			say, want = append(append(say, fmt.Sprintf("back %d\r\n", len(t))...), t...), append(want, t...)
		default:
			n := r.Intn(60)
			say, want = append(say, fmt.Sprintf("large %d\n", n)...), append(want, bytes.Repeat([]byte("0123456789"), 1000*n)...)
		}
	}
	if rude {
		switch r.Intn(3) {
		case 0:
			s.Write(say[:r.Intn(len(say)+1)])
			return ""
		case 1:
			s.Write([]byte("large 500\n"))
			s.Read(make([]byte, 10))
			return ""
		default:
			s.Write([]byte([]string{"crash\n", "fail\n", "back x\n"}[r.Intn(3)]))
			if b, _ := io.ReadAll(s); len(b) > 0 {
				return "an answer to a bad order"
			}
			return ""
		}
	}
	go func(r *mrand.Rand) {
		for at := 0; at < len(say); {
			n := min(len(say)-at, []int{1, 2, 3, 10, 100, 1000, 70000}[r.Intn(7)])
			s.Write(say[at : at+n])
			at += n
		}
		s.CloseWrite()
	}(mrand.New(mrand.NewSource(r.Int63())))
	got, err := io.ReadAll(s)
	if err != nil || !bytes.Equal(got, want) {
		return fmt.Sprintf("wanted %d bytes, got %d: %v", len(want), len(got), err)
	}
	return ""
}
func talk(port, dir string, count int, seed int64, polite bool) {
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(must(os.ReadFile(filepath.Join(dir, "root.pem"))))
	c := &tls.Config{RootCAs: pool, ServerName: "localhost"}
	var wg sync.WaitGroup
	var bad atomic.Int64
	next := make(chan int)
	for w := 0; w < 40; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range next {
				if why := conversation(port, c, mrand.New(mrand.NewSource(seed*1000003+int64(i))), i%2 == 1 && !polite); why != "" {
					if bad.Add(1) < 4 {
						fmt.Println(i, why)
					}
				}
			}
		}()
	}
	for i := 0; i < count; i++ {
		next <- i
	}
	close(next)
	wg.Wait()
	fmt.Println("wrong:", bad.Load())
}

func meddle(port string, at int) {
	l := must(net.Listen("tcp", "127.0.0.1:0"))
	fmt.Println(l.Addr().(*net.TCPAddr).Port)
	for {
		a := must(l.Accept())
		b := must(net.Dial("tcp", "127.0.0.1:"+port))
		go func() { io.Copy(b, a); b.(*net.TCPConn).CloseWrite() }()
		go func() {
			buf, seen := make([]byte, 4096), 0
			for {
				n, err := b.Read(buf)
				if at >= seen && at < seen+n {
					buf[at-seen] ^= 1
				}
				seen += n
				a.Write(buf[:n])
				if err != nil {
					a.Close()
					return
				}
			}
		}()
	}
}

func main() {
	a := os.Args[1:]
	switch a[0] {
	case "certs":
		certs(a[1])
	case "serve":
		serve(a[1], a[2], a[3])
	case "ask":
		ask(a[1], a[2], a[3])
	case "talk":
		talk(a[1], a[2], must(strconv.Atoi(a[3])), must(strconv.ParseInt(a[4], 10, 64)), len(a) > 5)
	case "web":
		web(a[1:])
	case "members":
		members(a[1])
	case "visit":
		visit(a[1], must(strconv.Atoi(a[2])), must(strconv.ParseInt(a[3], 10, 64)), append(a, "")[4])
	case "speed":
		speed(a[1], must(strconv.Atoi(a[2])))
	case "meddle":
		meddle(a[1], must(strconv.Atoi(a[2])))
	}
}
