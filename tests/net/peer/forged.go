//go:build go1.25

package main

import "net/http"

// forged is Go's own way to tell that another website sent something.
func forged(friend string) (func(*http.Request) bool, bool) {
	c := http.NewCrossOriginProtection()
	check(c.AddTrustedOrigin(friend))
	return func(r *http.Request) bool { return c.Check(r) != nil }, true
}
