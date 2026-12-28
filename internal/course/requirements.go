package course

import (
	"context"
	"os/exec"
	"regexp"
	"sync"
	"time"
)

var requirement = regexp.MustCompile(`^([\w.+-]+)(?:\s*>=\s*(\d+(?:\.\d+)*))?$`)

// firstVersion finds the version in the output of `<command> --version`.
// Words like "x86_64" or "c++17" don't count.
var firstVersion = regexp.MustCompile(`(?:^|[\s(v])(\d+(?:\.\d+)+|\d+)\b`)

// Asking a command for its version takes a while, and pages ask often.
var versions = struct {
	sync.Mutex
	known map[string]versionInfo
}{known: map[string]versionInfo{}}

type versionInfo struct {
	version string
	checked time.Time
}

// installed reports whether a requirement such as "python3" or
// "verilator >= 5" is met. If a command doesn't tell its version, it isn't.
func installed(req string) bool {
	m := requirement.FindStringSubmatch(req)
	if m == nil {
		return false
	}
	path, err := exec.LookPath(m[1])
	if err != nil {
		return false
	}
	if m[2] == "" {
		return true
	}
	version := commandVersion(m[1], path)
	return version != "" && !versionLess(version, m[2])
}

func commandVersion(name, path string) string {
	versions.Lock()
	defer versions.Unlock()
	if v, ok := versions.known[path]; ok && time.Since(v.checked) < time.Minute {
		return v.version
	}
	flag := "--version"
	if name == "iverilog" {
		flag = "-V"
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	out, _ := exec.CommandContext(ctx, path, flag).CombinedOutput()
	version := ""
	if m := firstVersion.FindSubmatch(out); m != nil {
		version = string(m[1])
	}
	versions.known[path] = versionInfo{version, time.Now()}
	return version
}
