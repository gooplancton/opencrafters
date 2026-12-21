package tester

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"

	"opencrafters/internal/archive"
	"opencrafters/internal/course"
	"opencrafters/internal/paths"
)

// Resolve returns the tester directory for a course: the course's own tester/
// directory if it has a test.sh, otherwise a tester previously fetched into
// $OPENCRAFTERS_HOME/testers/<slug>.
func Resolve(c *course.Course) (string, error) {
	for _, dir := range []string{c.TesterDir(), CacheDir(c.Slug)} {
		if _, err := os.Stat(filepath.Join(dir, "test.sh")); err == nil {
			return dir, nil
		}
	}
	return "", fmt.Errorf("no tester found for course %q.\n"+
		"Either add a tester/ directory containing test.sh to the course, or run\n"+
		"  opencrafters course fetch-tester %s\n"+
		"to fetch github.com/%s", c.Slug, c.Dir, DefaultRepository(c.Slug))
}

// CacheDir is where fetched testers are stored.
func CacheDir(slug string) string {
	return filepath.Join(paths.Home(), "testers", slug)
}

// DefaultRepository is the GitHub repository CodeCrafters publishes a course's tester in.
func DefaultRepository(slug string) string {
	return "codecrafters-io/" + slug + "-tester"
}

// Fetch installs the tester from a GitHub repository ("owner/name") into
// CacheDir(slug). It first tries the latest release binary and falls back to
// building from source with the Go toolchain.
func Fetch(slug, repository string, out io.Writer) (string, error) {
	if repository == "" {
		repository = DefaultRepository(slug)
	}
	dest := CacheDir(slug)
	tmp := dest + ".partial"
	_ = os.RemoveAll(tmp)
	if err := os.MkdirAll(tmp, 0o755); err != nil {
		return "", err
	}
	defer os.RemoveAll(tmp)

	err := fetchRelease(repository, tmp, out)
	if err != nil {
		fmt.Fprintf(out, "Could not download a release (%v)\nBuilding the tester from source instead...\n", err)
		_ = os.RemoveAll(tmp)
		_ = os.MkdirAll(tmp, 0o755)
		if err := buildFromSource(repository, tmp, out); err != nil {
			return "", err
		}
	}
	if _, err := os.Stat(filepath.Join(tmp, "test.sh")); err != nil {
		return "", fmt.Errorf("fetched tester has no test.sh")
	}
	_ = os.RemoveAll(dest)
	if err := os.Rename(tmp, dest); err != nil {
		return "", err
	}
	return dest, nil
}

func fetchRelease(repository, dest string, out io.Writer) error {
	resp, err := http.Get("https://api.github.com/repos/" + repository + "/releases/latest")
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("GitHub API returned %s", resp.Status)
	}
	var release struct {
		TagName string `json:"tag_name"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&release); err != nil || release.TagName == "" {
		return fmt.Errorf("could not read the latest release tag")
	}
	url := fmt.Sprintf("https://github.com/%s/releases/download/%s/%s_%s_%s.tar.gz",
		repository, release.TagName, release.TagName, runtime.GOOS, runtime.GOARCH)
	fmt.Fprintf(out, "Downloading %s\n", url)
	tarResp, err := http.Get(url)
	if err != nil {
		return err
	}
	defer tarResp.Body.Close()
	if tarResp.StatusCode != http.StatusOK {
		return fmt.Errorf("download returned %s", tarResp.Status)
	}
	return archive.ExtractTarGz(tarResp.Body, dest)
}

func buildFromSource(repository, dest string, out io.Writer) error {
	if _, err := exec.LookPath("go"); err != nil {
		return fmt.Errorf("building %s from source needs the Go toolchain: %w", repository, err)
	}
	src, err := os.MkdirTemp("", "opencrafters-tester-src-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(src)

	run := func(dir string, name string, args ...string) error {
		cmd := exec.Command(name, args...)
		cmd.Dir = dir
		cmd.Stdout, cmd.Stderr = out, out
		return cmd.Run()
	}
	if err := run("", "git", "clone", "--depth", "1", "https://github.com/"+repository+".git", src); err != nil {
		return fmt.Errorf("cloning %s: %w", repository, err)
	}
	if err := run(src, "go", "build", "-o", filepath.Join(dest, "tester"), "./cmd/tester"); err != nil {
		return fmt.Errorf("building %s: %w", repository, err)
	}
	script := "#!/bin/sh\nexec \"${TESTER_DIR}/tester\"\n"
	return os.WriteFile(filepath.Join(dest, "test.sh"), []byte(script), 0o755)
}
