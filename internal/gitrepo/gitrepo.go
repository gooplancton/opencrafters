// Package gitrepo manages the bare git repositories players push to, and
// serves them over git's smart HTTP protocol.
package gitrepo

import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/cgi"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// DefaultBranch is the branch whose pushes are tested.
const DefaultBranch = "master"

const hookTemplate = `#!/bin/sh
# Installed by OpenCrafters: sends pushes to the OpenCrafters server, which
# runs the tests and streams the results back to your terminal.
exec %q hook post-receive
`

func git(dir string, args ...string) (string, error) {
	cmd := exec.Command("git", args...)
	cmd.Dir = dir
	cmd.Env = append(os.Environ(),
		"GIT_AUTHOR_NAME=OpenCrafters", "GIT_AUTHOR_EMAIL=bot@opencrafters.local",
		"GIT_COMMITTER_NAME=OpenCrafters", "GIT_COMMITTER_EMAIL=bot@opencrafters.local",
	)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("git %s: %v: %s", strings.Join(args, " "), err, strings.TrimSpace(stderr.String()))
	}
	return strings.TrimSpace(string(out)), nil
}

// Create initialises a bare repository at bareDir whose first commit holds the
// contents of starterDir plus extra (path -> content, for files the starter
// doesn't have), and installs the post-receive hook.
func Create(bareDir, starterDir string, extra map[string]string, executable string) error {
	if _, err := os.Stat(bareDir); err == nil {
		return fmt.Errorf("%s already exists", bareDir)
	}
	if _, err := git("", "init", "--quiet", "--bare", "--initial-branch="+DefaultBranch, bareDir); err != nil {
		return err
	}
	if _, err := git(bareDir, "config", "http.receivepack", "true"); err != nil {
		return err
	}

	work, err := os.MkdirTemp("", "opencrafters-starter-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(work)
	if err := copyTree(starterDir, work); err != nil {
		return err
	}
	for rel, content := range extra {
		path := filepath.Join(work, rel)
		if _, err := os.Lstat(path); err == nil {
			continue
		}
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			return err
		}
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			return err
		}
	}
	steps := [][]string{
		{"init", "--quiet", "--initial-branch=" + DefaultBranch},
		{"add", "--all"},
		{"commit", "--quiet", "--no-verify", "-m", "init [opencrafters]"},
		{"push", "--quiet", bareDir, DefaultBranch},
	}
	for _, args := range steps {
		if _, err := git(work, args...); err != nil {
			os.RemoveAll(bareDir)
			return err
		}
	}
	return InstallHook(bareDir, executable)
}

func copyTree(src, dst string) error {
	// cp -a keeps modes and symlinks; .git directories of compiled starters are skipped by git add.
	cmd := exec.Command("cp", "-a", src+"/.", dst)
	if out, err := cmd.CombinedOutput(); err != nil {
		return fmt.Errorf("copying starter code: %v: %s", err, out)
	}
	_ = os.RemoveAll(filepath.Join(dst, ".git"))
	return nil
}

// InstallHook (re)writes the post-receive hook so it calls executable.
func InstallHook(bareDir, executable string) error {
	hook := filepath.Join(bareDir, "hooks", "post-receive")
	if err := os.MkdirAll(filepath.Dir(hook), 0o755); err != nil {
		return err
	}
	return os.WriteFile(hook, []byte(fmt.Sprintf(hookTemplate, executable)), 0o755)
}

// Export writes the tree of commit into dest (which must exist).
func Export(bareDir, commit, dest string) error {
	archive := exec.Command("git", "--git-dir", bareDir, "archive", "--format=tar", commit)
	// -m: files get the current time rather than the commit time (1s
	// resolution), so incremental builds always see pushed code as new.
	extract := exec.Command("tar", "-x", "-m", "-C", dest)
	pipe, err := archive.StdoutPipe()
	if err != nil {
		return err
	}
	extract.Stdin = pipe
	var stderr bytes.Buffer
	archive.Stderr, extract.Stderr = &stderr, &stderr
	if err := extract.Start(); err != nil {
		return err
	}
	if err := archive.Run(); err != nil {
		_ = extract.Wait()
		return fmt.Errorf("git archive %s: %v: %s", commit, err, stderr.String())
	}
	if err := extract.Wait(); err != nil {
		return fmt.Errorf("extracting %s: %v: %s", commit, err, stderr.String())
	}
	return nil
}

// CommitMessage returns the subject line of commit.
func CommitMessage(bareDir, commit string) string {
	msg, _ := git("", "--git-dir", bareDir, "log", "-1", "--format=%s", commit)
	return msg
}

// HTTPHandler serves every repository under root via git-http-backend at
// URLs like <prefix>/<id>.git. Output is flushed as it is produced so hook
// output (test logs) streams to the pushing client live.
func HTTPHandler(root, prefix string) (http.Handler, error) {
	execPath, err := git("", "--exec-path")
	if err != nil {
		return nil, err
	}
	backend := filepath.Join(execPath, "git-http-backend")
	if _, err := os.Stat(backend); err != nil {
		return nil, fmt.Errorf("git-http-backend not found at %s", backend)
	}
	h := &cgi.Handler{
		Path: backend,
		Root: prefix,
		Env: []string{
			"GIT_PROJECT_ROOT=" + root,
			"GIT_HTTP_EXPORT_ALL=1",
		},
		InheritEnv: []string{"PATH", "HOME", "OPENCRAFTERS_HOME", "TMPDIR", "LANG"},
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h.ServeHTTP(flushWriter{w}, r)
	}), nil
}

type flushWriter struct{ http.ResponseWriter }

func (f flushWriter) Write(b []byte) (int, error) {
	n, err := f.ResponseWriter.Write(b)
	if fl, ok := f.ResponseWriter.(http.Flusher); ok {
		fl.Flush()
	}
	return n, err
}
