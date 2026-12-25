//go:build !go1.25

package main

import "net/http"

func forged(string) (func(*http.Request) bool, bool) { return nil, false }
