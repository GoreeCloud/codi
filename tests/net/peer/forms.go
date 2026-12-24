package main

import (
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
)

// members says what it understood of forms that can hold files, and refuses what other websites send. For `tests/sessions.py`.
func members(friend string) {
	l := must(net.Listen("tcp", "127.0.0.1:0"))
	fmt.Println(l.Addr().(*net.TCPAddr).Port)
	guard, known := forged(friend)
	check(http.Serve(l, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/guard" {
			if !known {
				http.Error(w, "this Go is too old", 501)
			} else if guard(r) {
				http.Error(w, "forged", 403)
			} else {
				io.WriteString(w, "fine")
			}
			return
		}
		said, err := parts(r)
		if err != nil {
			http.Error(w, "damaged: "+err.Error(), 400)
			return
		}
		io.WriteString(w, said)
	})))
}
func parts(r *http.Request) (string, error) {
	m, err := r.MultipartReader()
	if err != nil {
		return "", err
	}
	var out strings.Builder
	for {
		p, err := m.NextRawPart()
		if errors.Is(err, io.EOF) {
			return out.String(), nil
		}
		if err != nil {
			return "", err
		}
		data, err := io.ReadAll(p)
		if err != nil {
			return "", err
		}
		file := "-"
		if strings.Contains(strings.ToLower(p.Header.Get("Content-Disposition")), "filename") {
			file = "f" + hex.EncodeToString([]byte(p.FileName()))
		}
		fmt.Fprintf(&out, "n%s %s k%s d%s\n", hex.EncodeToString([]byte(p.FormName())), file, hex.EncodeToString([]byte(p.Header.Get("Content-Type"))), hex.EncodeToString(data))
	}
}
