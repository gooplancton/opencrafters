// Package tester runs a course's tester against a player's code using the
// CodeCrafters tester protocol:
//
//   - the tester lives in a directory containing an executable test.sh
//   - CODECRAFTERS_REPOSITORY_DIR points at the code under test
//   - CODECRAFTERS_TEST_CASES_JSON lists the stages to run, as
//     [{"slug": "...", "tester_log_prefix": "...", "title": "..."}]
//   - TESTER_DIR points at the tester directory
//   - the tester exits 0 when every test case passed
//
// Before the tester runs, .codecrafters/compile.sh is executed (output
// prefixed with [compile]) and .codecrafters/run.sh is copied to
// your_program.sh, mirroring CodeCrafters' remote test runner.
package tester

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"opencrafters/internal/course"
)

// DefaultTimeout bounds a whole test run (compile + tests).
const DefaultTimeout = 5 * time.Minute

type testCase struct {
	Slug            string `json:"slug"`
	TesterLogPrefix string `json:"tester_log_prefix"`
	Title           string `json:"title"`
}

// TestCasesJSON encodes stages in the CODECRAFTERS_TEST_CASES_JSON format.
func TestCasesJSON(stages []*course.Stage) string {
	cases := make([]testCase, len(stages))
	for i, s := range stages {
		cases[i] = testCase{Slug: s.Slug, TesterLogPrefix: s.LogPrefix(), Title: s.Title()}
	}
	b, _ := json.Marshal(cases)
	return string(b)
}

// Job describes one test run.
type Job struct {
	Course    *course.Course
	Language  string
	TesterDir string
	CodeDir   string // a scratch copy of the code: it gets modified (build output, your_program.sh)
	Stages    []*course.Stage
	Out       io.Writer

	// CacheDir keeps build output between runs. Each repository needs its own:
	// with a shared one, two runs at the same time could test each other's
	// program. In a container, only its last element is used.
	CacheDir string
}

// Execute compiles and tests the job's code with the course's runner (see
// course.Course.Runner): natively, or in a Docker container.
func Execute(ctx context.Context, job Job) (bool, error) {
	if len(job.Stages) == 0 {
		return false, errors.New("no stages to test")
	}
	ctx, cancel := context.WithTimeout(ctx, DefaultTimeout)
	defer cancel()
	runner, missing := job.Course.Runner(job.Language)
	if runner == course.RunnerDocker {
		ok, err := runDocker(ctx, job)
		if err != nil && len(missing) > 0 {
			err = fmt.Errorf("%w\nOn Linux you don't need Docker for this course if you install: %s", err, strings.Join(missing, ", "))
		}
		return ok, err
	}
	return runNative(ctx, job)
}

// runNative runs the compile step and the tester directly on this machine.
func runNative(ctx context.Context, job Job) (bool, error) {
	testerDir, codeDir, out := job.TesterDir, job.CodeDir, job.Out
	if err := os.MkdirAll(job.CacheDir, 0o755); err != nil {
		return false, err
	}
	// A tester may need building first (compiled testers): tester/build.sh.
	if buildScript := filepath.Join(testerDir, "build.sh"); fileExists(buildScript) {
		var log bytes.Buffer
		cmd := exec.CommandContext(ctx, "sh", buildScript)
		cmd.Dir = testerDir
		cmd.Stdout, cmd.Stderr = &log, &log
		if err := cmd.Run(); err != nil {
			pw := NewPrefixWriter(out, "\x1b[33m[tester build]\x1b[0m ")
			_, _ = pw.Write(log.Bytes())
			pw.Flush()
			return false, fmt.Errorf("building the tester failed: %w", err)
		}
	}

	testScript := filepath.Join(testerDir, "test.sh")
	if _, err := os.Stat(testScript); err != nil {
		return false, fmt.Errorf("tester is missing test.sh (looked in %s)", testerDir)
	}

	compileScript := filepath.Join(codeDir, ".codecrafters", "compile.sh")
	if _, err := os.Stat(compileScript); err == nil {
		pw := NewPrefixWriter(out, "\x1b[33m[compile]\x1b[0m ")
		pw.leading = "\n"
		cmd := exec.CommandContext(ctx, "sh", compileScript)
		cmd.Dir = codeDir
		cmd.Env = baseEnv(job)
		cmd.Stdout, cmd.Stderr = pw, pw
		err := cmd.Run()
		pw.Flush()
		if pw.wrote {
			fmt.Fprintln(out)
		}
		if err != nil {
			if ctx.Err() != nil {
				return false, nil
			}
			fmt.Fprintf(out, "\x1b[31mCompilation failed:\x1b[0m %v\n", err)
			return false, nil
		}
	}

	if runScript, err := os.ReadFile(filepath.Join(codeDir, ".codecrafters", "run.sh")); err == nil {
		if err := os.WriteFile(filepath.Join(codeDir, "your_program.sh"), runScript, 0o755); err != nil {
			return false, err
		}
		_ = os.Chmod(filepath.Join(codeDir, "your_program.sh"), 0o755)
	}

	var cmd *exec.Cmd
	if fi, err := os.Stat(testScript); err == nil && fi.Mode()&0o111 != 0 {
		cmd = exec.CommandContext(ctx, testScript)
	} else {
		cmd = exec.CommandContext(ctx, "bash", testScript)
	}
	cmd.Dir = codeDir
	cmd.Env = baseEnv(job)
	cmd.Stdout, cmd.Stderr = out, out
	cmd.WaitDelay = 2 * time.Second
	err := cmd.Run()
	if ctx.Err() == context.DeadlineExceeded {
		fmt.Fprintf(out, "\n\x1b[31mTimed out after %s.\x1b[0m\n", DefaultTimeout)
		return false, nil
	}
	if err != nil {
		var exitErr *exec.ExitError
		if errors.As(err, &exitErr) {
			return false, nil
		}
		return false, fmt.Errorf("running tester: %w", err)
	}
	return true, nil
}

func fileExists(p string) bool {
	_, err := os.Stat(p)
	return err == nil
}

func baseEnv(job Job) []string {
	return append(os.Environ(),
		"CODECRAFTERS_REPOSITORY_DIR="+job.CodeDir,
		"CODECRAFTERS_TEST_CASES_JSON="+TestCasesJSON(job.Stages),
		"TESTER_DIR="+job.TesterDir,
		"OPENCRAFTERS_CACHE_DIR="+job.CacheDir,
	)
}

// PrefixWriter prefixes each line written to it.
type PrefixWriter struct {
	mu     sync.Mutex
	w      io.Writer
	prefix string
	buf    bytes.Buffer

	leading string // written once before the first line
	wrote   bool
}

func (p *PrefixWriter) writeLine(line []byte) error {
	if !p.wrote {
		p.wrote = true
		if _, err := io.WriteString(p.w, p.leading); err != nil {
			return err
		}
	}
	_, err := fmt.Fprintf(p.w, "%s%s", p.prefix, line)
	return err
}

func NewPrefixWriter(w io.Writer, prefix string) *PrefixWriter {
	return &PrefixWriter{w: w, prefix: prefix}
}

func (p *PrefixWriter) Write(b []byte) (int, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.buf.Write(b)
	for {
		line, err := p.buf.ReadBytes('\n')
		if err != nil {
			// incomplete line: put it back
			rest := append([]byte(nil), line...)
			p.buf.Reset()
			p.buf.Write(rest)
			break
		}
		if err := p.writeLine(line); err != nil {
			return 0, err
		}
	}
	return len(b), nil
}

// Flush writes any trailing partial line.
func (p *PrefixWriter) Flush() {
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.buf.Len() > 0 {
		_ = p.writeLine(append(p.buf.Bytes(), '\n'))
		p.buf.Reset()
	}
}
