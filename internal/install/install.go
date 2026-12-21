// Package install installs courses from git repositories (or local paths)
// into $OPENCRAFTERS_HOME/courses and makes sure each has a tester.
package install

import (
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"

	"opencrafters/internal/course"
	"opencrafters/internal/paths"
	"opencrafters/internal/tester"
)

var githubShorthand = regexp.MustCompile(`^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$`)

// IsRemote reports whether src names a git repository rather than a local directory.
func IsRemote(src string) bool {
	if fi, err := os.Stat(src); err == nil && fi.IsDir() {
		return false
	}
	return strings.Contains(src, "://") || strings.HasPrefix(src, "git@") ||
		strings.HasPrefix(src, "github.com/") || githubShorthand.MatchString(src)
}

// NormalizeURL turns "github.com/owner/repo", "owner/repo" and browser URLs
// such as https://github.com/owner/repo/tree/main into a clonable URL.
func NormalizeURL(src string) string {
	src = strings.TrimSpace(src)
	if githubShorthand.MatchString(src) && !strings.Contains(src, ":") {
		src = "https://github.com/" + src
	}
	if strings.HasPrefix(src, "github.com/") {
		src = "https://" + src
	}
	if strings.HasPrefix(src, "https://github.com/") || strings.HasPrefix(src, "http://github.com/") {
		parts := strings.Split(strings.TrimPrefix(strings.TrimPrefix(src, "https://"), "http://"), "/")
		if len(parts) >= 3 {
			src = "https://github.com/" + parts[1] + "/" + strings.TrimSuffix(parts[2], ".git")
		}
	}
	return strings.TrimSuffix(src, "/")
}

func sameRemote(a, b string) bool {
	norm := func(s string) string { return strings.ToLower(strings.TrimSuffix(NormalizeURL(s), ".git")) }
	return norm(a) == norm(b)
}

// Course installs the course at src (git URL, GitHub owner/repo, or local
// directory) and returns it. A course already installed from the same git
// URL is updated with a fast-forward pull instead of cloned again. If the
// course doesn't ship a tester, its CodeCrafters tester is fetched; failing
// to fetch one is reported to out but is not an error.
func Course(src string, out io.Writer) (*course.Course, error) {
	if err := os.MkdirAll(paths.CoursesDir(), 0o755); err != nil {
		return nil, err
	}
	var c *course.Course
	var err error
	if IsRemote(src) {
		c, err = installRemote(NormalizeURL(src), out)
	} else {
		c, err = installLocal(src)
	}
	if err != nil {
		return nil, err
	}
	if _, err := tester.Resolve(c); err != nil {
		fmt.Fprintf(out, "Fetching the tester for %s...\n", c.Name)
		if _, err := tester.Fetch(c.Slug, "", out); err != nil {
			fmt.Fprintf(out, "Could not fetch a tester: %v\n", err)
		}
	}
	return c, nil
}

func installLocal(src string) (*course.Course, error) {
	abs, err := filepath.Abs(src)
	if err != nil {
		return nil, err
	}
	c, err := course.Load(abs)
	if err != nil {
		return nil, err
	}
	link := filepath.Join(paths.CoursesDir(), c.Slug)
	if target, err := os.Readlink(link); err == nil && target == abs {
		return c, nil
	}
	if _, err := os.Lstat(link); err == nil {
		return nil, fmt.Errorf("a course named %q is already installed at %s", c.Slug, link)
	}
	return c, os.Symlink(abs, link)
}

func installRemote(url string, out io.Writer) (*course.Course, error) {
	// Already installed from this URL? Update it.
	entries, _ := os.ReadDir(paths.CoursesDir())
	for _, e := range entries {
		dir := filepath.Join(paths.CoursesDir(), e.Name())
		origin, err := gitOutput(dir, "remote", "get-url", "origin")
		if err != nil || !sameRemote(origin, url) {
			continue
		}
		fmt.Fprintf(out, "Updating %s...\n", dir)
		if err := gitRun(out, dir, "pull", "--ff-only", "--quiet"); err != nil {
			fmt.Fprintf(out, "Could not update (%v); using the installed version.\n", err)
		}
		return course.Load(dir)
	}

	tmp, err := os.MkdirTemp(paths.CoursesDir(), ".installing-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(tmp)
	clone := filepath.Join(tmp, "course")
	fmt.Fprintf(out, "Cloning %s...\n", url)
	if err := gitRun(out, "", "clone", "--quiet", "--depth", "1", url, clone); err != nil {
		return nil, fmt.Errorf("cloning %s: %w", url, err)
	}
	c, err := course.Load(clone)
	if err != nil {
		return nil, err
	}
	dir := filepath.Join(paths.CoursesDir(), c.Slug)
	if _, err := os.Lstat(dir); err == nil {
		return nil, fmt.Errorf("a different course named %q is already installed at %s", c.Slug, dir)
	}
	if err := os.Rename(clone, dir); err != nil {
		return nil, err
	}
	fmt.Fprintf(out, "Installed %s in %s\n", c.Name, dir)
	return course.Load(dir)
}

func gitOutput(dir string, args ...string) (string, error) {
	cmd := exec.Command("git", args...)
	cmd.Dir = dir
	b, err := cmd.Output()
	return strings.TrimSpace(string(b)), err
}

func gitRun(out io.Writer, dir string, args ...string) error {
	cmd := exec.Command("git", args...)
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), "GIT_TERMINAL_PROMPT=0")
	cmd.Stdout, cmd.Stderr = out, out
	return cmd.Run()
}
