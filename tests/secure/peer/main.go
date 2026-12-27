// The other side for tests/secure.py, with Go's own cryptography, which shares no code with OpenSSL. It answers one line after another.
//
//	keys                       makes a key of each kind: "es256 PRIVATE PUBLIC es256 X Y", in PEM and as numbers
//	sign KIND DATA FORM        signs with that key; FORM is raw or der
//	check KIND PEM DATA SIG    whether a signature is right
//	list                       the public keys as a JSON Web Key Set
//	token KIND ID CLAIMS       makes a signed token
//	open KIND PEM TOKEN        the claims of a token, if its signature is right
//	lock KEY DATA ABOUT        seals as std.sealing does; KEY is in hexadecimal digits
//	unlock KEY SEALED ABOUT    opens that, or says "no"
package main

import (
	"bufio"
	"bytes"
	"crypto"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/rsa"
	"crypto/sha1"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"math/big"
	"os"
	"strings"
)

func must[T any](v T, err error) T {
	if err != nil {
		panic(err)
	}
	return v
}

var ec = must(ecdsa.GenerateKey(elliptic.P256(), rand.Reader))
var rs = must(rsa.GenerateKey(rand.Reader, 2048))
var _, ed = must2(ed25519.GenerateKey(rand.Reader))

func must2[A, B any](a A, b B, err error) (A, B) { must(0, err); return a, b }
func signer(kind string) crypto.Signer {
	return map[string]crypto.Signer{"es256": ec, "rs256": rs, "ed25519": ed}[kind]
}
func unhex(s string) []byte {
	if s == "-" {
		return nil
	}
	return must(hex.DecodeString(s))
}
func box(key string) cipher.AEAD { return must(cipher.NewGCM(must(aes.NewCipher(unhex(key))))) }
func sign(kind string, data []byte, form string) []byte {
	sum := sha256.Sum256(data)
	switch kind {
	case "es256":
		if form == "der" {
			return must(ecdsa.SignASN1(rand.Reader, ec, sum[:]))
		}
		r, s := must2(ecdsa.Sign(rand.Reader, ec, sum[:]))
		return append(r.FillBytes(make([]byte, 32)), s.FillBytes(make([]byte, 32))...)
	case "rs256":
		return must(rsa.SignPKCS1v15(rand.Reader, rs, crypto.SHA256, sum[:]))
	}
	return ed25519.Sign(ed, data)
}
func check(text, data, sig []byte) bool {
	b, rest := pem.Decode(text)
	if b == nil || len(rest) > 0 {
		return false
	}
	sum := sha256.Sum256(data)
	switch k := must(x509.ParsePKIXPublicKey(b.Bytes)).(type) {
	case *ecdsa.PublicKey:
		return len(sig) == 64 && ecdsa.Verify(k, sum[:], new(big.Int).SetBytes(sig[:32]), new(big.Int).SetBytes(sig[32:]))
	case *rsa.PublicKey:
		return rsa.VerifyPKCS1v15(k, crypto.SHA256, sum[:], sig) == nil
	case ed25519.PublicKey:
		return ed25519.Verify(k, data, sig)
	}
	return false
}
func text(kind string, der []byte) string {
	return hex.EncodeToString(pem.EncodeToMemory(&pem.Block{Type: kind, Bytes: der}))
}

var url = base64.RawURLEncoding
var names = map[string]string{"es256": "ES256", "rs256": "RS256", "ed25519": "EdDSA"}

func main() {
	in := bufio.NewScanner(os.Stdin)
	in.Buffer(nil, 1<<26)
	for in.Scan() {
		a := strings.Split(in.Text(), " ")
		switch a[0] {
		case "keys":
			x, y := ec.X.FillBytes(make([]byte, 32)), ec.Y.FillBytes(make([]byte, 32))
			for _, k := range []string{"es256", "rs256", "ed25519"} {
				s := signer(k)
				fmt.Printf("%s %s ", text("PRIVATE KEY", must(x509.MarshalPKCS8PrivateKey(s))), text("PUBLIC KEY", must(x509.MarshalPKIXPublicKey(s.Public()))))
			}
			// The older form that OpenSSL and others still write.
			fmt.Printf("%s %s ", text("EC PRIVATE KEY", must(x509.MarshalECPrivateKey(ec))), text("RSA PRIVATE KEY", x509.MarshalPKCS1PrivateKey(rs)))
			fmt.Printf("%x:%x %x:%x %x\n", x, y, rs.N.Bytes(), big.NewInt(int64(rs.E)).Bytes(), []byte(ed.Public().(ed25519.PublicKey)))
		case "sign":
			fmt.Printf("%x\n", sign(a[1], unhex(a[2]), a[3]))
		case "check":
			fmt.Println(check(unhex(a[1]), unhex(a[2]), unhex(a[3])))
		case "list":
			u := func(b []byte) string { return url.EncodeToString(b) }
			fmt.Println(string(must(json.Marshal(map[string]any{"keys": []map[string]any{
				{"kid": "enc", "kty": "RSA", "use": "enc", "n": u(rs.N.Bytes()), "e": "AQAB"},
				{"kid": "oaep", "kty": "RSA", "alg": "RSA-OAEP", "n": u(rs.N.Bytes()), "e": "AQAB"},
				{"kid": "es256", "kty": "EC", "crv": "P-256", "use": "sig", "x": u(ec.X.FillBytes(make([]byte, 32))), "y": u(ec.Y.FillBytes(make([]byte, 32)))},
				{"kid": "rs256", "kty": "RSA", "alg": "RS256", "use": "sig", "x5c": []string{"x"}, "n": u(rs.N.Bytes()), "e": "AQAB"},
				{"kid": "ed25519", "kty": "OKP", "crv": "Ed25519", "x": u(ed.Public().(ed25519.PublicKey))},
				{"kid": "p384", "kty": "EC", "crv": "P-384", "x": "AA", "y": "AA"}}}))))
		case "token":
			t := url.EncodeToString([]byte(fmt.Sprintf(`{"typ":"JWT","kid":%q,"alg":%q}`, a[2], names[a[1]]))) + "." + url.EncodeToString(unhex(a[3]))
			fmt.Println(t + "." + url.EncodeToString(sign(a[1], []byte(t), "raw")))
		case "lock":
			once := make([]byte, 12)
			must(rand.Read(once))
			fmt.Println(hex.EncodeToString(box(a[1]).Seal(append([]byte{1}, once...), once, unhex(a[2]), unhex(a[3]))))
		case "unlock":
			s := unhex(a[2])
			d, err := box(a[1]).Open(nil, s[1:13], s[13:], unhex(a[3]))
			if err != nil {
				fmt.Println("no")
			} else if len(d) == 0 {
				fmt.Println("-")
			} else {
				fmt.Println(hex.EncodeToString(d))
			}
		case "sha1":
			fmt.Printf("%x\n", sha1.Sum(unhex(a[1])))
		case "old-lock":
			d := unhex(a[3])
			n := 16 - len(d)%16
			d = append(d, bytes.Repeat([]byte{byte(n)}, n)...)
			cipher.NewCBCEncrypter(must(aes.NewCipher(unhex(a[1]))), unhex(a[2])).CryptBlocks(d, d)
			fmt.Printf("%x\n", d)
		case "old-open":
			// What comes out, with a padding that is taken off only if all of it is right.
			d := unhex(a[3])
			cipher.NewCBCDecrypter(must(aes.NewCipher(unhex(a[1]))), unhex(a[2])).CryptBlocks(d, d)
			n := int(d[len(d)-1])
			if n < 1 || n > 16 || !bytes.HasSuffix(d, bytes.Repeat([]byte{byte(n)}, n)) {
				fmt.Println("no")
			} else if n == len(d) {
				fmt.Println("-")
			} else {
				fmt.Printf("%x\n", d[:len(d)-n])
			}
		case "open":
			p := strings.Split(a[2], ".")
			if len(p) != 3 || !check(unhex(a[1]), []byte(p[0]+"."+p[1]), must(url.DecodeString(p[2]))) {
				fmt.Println("wrong")
				break
			}
			var b bytes.Buffer
			must(0, json.Compact(&b, must(url.DecodeString(p[1]))))
			fmt.Println(string(must(url.DecodeString(p[0]))) + "\t" + b.String())
		}
	}
}
