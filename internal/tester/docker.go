package tester

import (
	"bytes"
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"opencrafters/internal/archive"
	"opencrafters/internal/course"
	"opencrafters/internal/store"
)

// initScript runs inside the test container. The code arrives as a gzipped
// tarball on stdin rather than through a bind mount, so the runner works with
// any Docker host, including VMs (Colima, Docker Desktop) that can't see the
// host's temporary directories.
const initScript = `#!/bin/sh
set -e
mkdir -p "$CODECRAFTERS_REPOSITORY_DIR" "$OPENCRAFTERS_CACHE_DIR"
# -m: give files the current time, so incremental builds (cargo, make...)
# never mistake new code for older than their previous build.
tar -xzmf - -C "$CODECRAFTERS_REPOSITORY_DIR"
cd "$CODECRAFTERS_REPOSITORY_DIR"

# POSIX sh has no pipefail: the compile step signals failure by killing us.
self=$$
trap 'exit 1' TERM
prefix=$(printf '\033[33m[compile]\033[0m ')
if [ -f .codecrafters/compile.sh ]; then
  echo ""
  (sh .codecrafters/compile.sh || { echo "Compilation failed"; kill -s TERM $self; }) 2>&1 | sed "s/^/$prefix/"
  echo ""
fi
if [ -f .codecrafters/run.sh ]; then
  cp .codecrafters/run.sh your_program.sh
  chmod +x your_program.sh
fi
exec "$TESTER_DIR/test.sh"
`

const (
	containerTesterDir = "/var/opt/tester"
	containerCodeDir   = "/app"
	containerCacheDir  = "/var/cache/opencrafters"
)

// DockerAvailable reports whether a Docker daemon can be reached.
func DockerAvailable(ctx context.Context) error {
	if _, err := exec.LookPath("docker"); err != nil {
		return fmt.Errorf("this course runs its tests in Docker, but the docker command isn't installed")
	}
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	out, err := exec.CommandContext(ctx, "docker", "info", "--format", "{{.ServerVersion}}").CombinedOutput()
	if err != nil {
		return fmt.Errorf("this course runs its tests in Docker, but the Docker daemon isn't reachable "+
			"(start Docker Desktop, or run `colima start`): %s", strings.TrimSpace(lastLine(string(out))))
	}
	return nil
}

func lastLine(s string) string {
	lines := strings.Split(strings.TrimSpace(s), "\n")
	return lines[len(lines)-1]
}

func imageName(c *course.Course, lang string) string {
	return "opencrafters/" + strings.ToLower(c.Slug+"-"+lang)
}

// buildEnvArgs forwards proxy settings to image builds (Docker treats these
// as predefined build arguments), and OPENCRAFTERS_DOCKER_BUILD_NETWORK
// (e.g. "host") for proxies that only listen on the host.
func buildEnvArgs() []string {
	var args []string
	for _, name := range []string{"HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"} {
		if v := os.Getenv(name); v != "" {
			args = append(args, "--build-arg", name+"="+v)
		}
	}
	if network := os.Getenv("OPENCRAFTERS_DOCKER_BUILD_NETWORK"); network != "" {
		args = append(args, "--network", network)
	}
	return args
}

func dockerBuild(ctx context.Context, out io.Writer, contextDir string, args ...string) error {
	full := append([]string{"build", "--quiet"}, buildEnvArgs()...)
	cmd := exec.CommandContext(ctx, "docker", append(full, append(args, contextDir)...)...)
	var log bytes.Buffer
	cmd.Stdout, cmd.Stderr = &log, &log
	if err := cmd.Run(); err != nil {
		pw := NewPrefixWriter(out, "\x1b[33m[docker]\x1b[0m ")
		_, _ = pw.Write(log.Bytes())
		pw.Flush()
		return fmt.Errorf("building the test image failed")
	}
	return nil
}

// buildImage builds the course's image for lang (from dockerfiles/) with the
// tester and init script layered on top. Docker's layer cache makes this
// nearly free after the first run.
func buildImage(ctx context.Context, c *course.Course, lang, testerDir, codeDir string, out io.Writer) (string, error) {
	dockerfile, err := c.DockerfilePath(lang)
	if err != nil {
		return "", err
	}
	base := imageName(c, lang) + "-base"
	if err := dockerBuild(ctx, out, codeDir, "-t", base, "-f", dockerfile); err != nil {
		return "", err
	}

	buildDir, err := os.MkdirTemp("", "opencrafters-image-")
	if err != nil {
		return "", err
	}
	defer os.RemoveAll(buildDir)
	if err := course.CopyDir(testerDir, filepath.Join(buildDir, "tester")); err != nil {
		return "", err
	}
	_ = os.RemoveAll(filepath.Join(buildDir, "tester", "target")) // never ship local build output
	if err := os.WriteFile(filepath.Join(buildDir, "init.sh"), []byte(initScript), 0o755); err != nil {
		return "", err
	}
	layer := fmt.Sprintf(`FROM %s
COPY tester %s
COPY init.sh /opt/opencrafters/init.sh
RUN if [ -f %[2]s/build.sh ]; then sh %[2]s/build.sh; fi
`, base, containerTesterDir)
	if err := os.WriteFile(filepath.Join(buildDir, "Dockerfile"), []byte(layer), 0o644); err != nil {
		return "", err
	}
	image := imageName(c, lang)
	if err := dockerBuild(ctx, out, buildDir, "-t", image); err != nil {
		return "", err
	}
	return image, nil
}

func runDocker(ctx context.Context, job Job) (bool, error) {
	if err := DockerAvailable(ctx); err != nil {
		return false, err
	}
	fmt.Fprintf(job.Out, "\x1b[2m[docker] Preparing the test image (the first run can take a few minutes)...\x1b[0m\n")
	image, err := buildImage(ctx, job.Course, job.Language, job.TesterDir, job.CodeDir, job.Out)
	if err != nil {
		return false, err
	}

	files, err := listTree(job.CodeDir)
	if err != nil {
		return false, err
	}
	var tarball bytes.Buffer
	if err := archive.WriteTarGz(&tarball, job.CodeDir, files); err != nil {
		return false, err
	}

	name := "opencrafters-run-" + store.NewID(6)
	args := []string{
		"run", "--rm", "-i", "--name", name,
		"-e", "CODECRAFTERS_REPOSITORY_DIR=" + containerCodeDir,
		"-e", "CODECRAFTERS_TEST_CASES_JSON=" + TestCasesJSON(job.Stages),
		"-e", "TESTER_DIR=" + containerTesterDir,
		"-e", "OPENCRAFTERS_CACHE_DIR=" + containerCacheDir + "/" + filepath.Base(job.CacheDir),
		// Persist build caches (cargo, ...) between runs of the same course and language.
		"-v", "opencrafters-cache-" + strings.ToLower(job.Course.Slug+"-"+job.Language) + ":" + containerCacheDir,
	}
	for _, cap := range job.Course.Config.Docker.Capabilities {
		args = append(args, "--cap-add", cap)
	}
	args = append(args, image, "sh", "/opt/opencrafters/init.sh")

	cmd := exec.Command("docker", args...)
	cmd.Stdin = &tarball
	cmd.Stdout, cmd.Stderr = job.Out, job.Out
	if err := cmd.Start(); err != nil {
		return false, err
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	select {
	case err = <-done:
	case <-ctx.Done():
		// Killing the docker CLI doesn't stop the container: remove it.
		_ = exec.Command("docker", "rm", "-f", name).Run()
		<-done
		if ctx.Err() == context.DeadlineExceeded {
			fmt.Fprintf(job.Out, "\n\x1b[31mTimed out after %s.\x1b[0m\n", DefaultTimeout)
		}
		return false, nil
	}
	if err != nil {
		if _, ok := err.(*exec.ExitError); ok {
			return false, nil
		}
		return false, fmt.Errorf("running the test container: %w", err)
	}
	return true, nil
}

// listTree returns every regular file and symlink under root, relative to it.
func listTree(root string) ([]string, error) {
	var files []string
	err := filepath.Walk(root, func(path string, info os.FileInfo, err error) error {
		if err != nil {
			return err
		}
		if info.IsDir() {
			if info.Name() == ".git" && path != root {
				return filepath.SkipDir
			}
			return nil
		}
		rel, _ := filepath.Rel(root, path)
		files = append(files, rel)
		return nil
	})
	return files, err
}
