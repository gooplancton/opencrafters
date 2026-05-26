package actions

import (
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"opencrafters/internal/state"
)

// TestOutcome is returned by RunTest.
type TestOutcome struct {
	Passed       bool
	FailedStep   *state.Step // which step failed; nil when all passed
	IsRegression bool        // true when FailedStep was previously completed
	NextStep     *state.Step // next step to work on; nil when challenge is complete or tests failed
}

// RunTest runs the test suite up to and including stepID, checking all prior
// steps for regressions before testing the target step. If onlyStep is true,
// only the target step is executed. On full success it advances progression.
func RunTest(s *state.AppState, stepID, langOverride string, out io.Writer, onlyStep bool) (*TestOutcome, error) {
	target := s.StepByID(stepID)
	if target == nil {
		return nil, fmt.Errorf("step %q not found", stepID)
	}

	_, lang, err := s.EffectiveLanguage(langOverride)
	if err != nil {
		return nil, err
	}

	if lang.Build != "" {
		fmt.Fprintln(out, "Building...")
		buildCmd := exec.Command("sh", "-c", lang.Build)
		buildCmd.Dir = s.ChallengeDir
		buildCmd.Stdout = out
		buildCmd.Stderr = out
		if err := buildCmd.Run(); err != nil {
			return nil, fmt.Errorf("build failed: %w", err)
		}
		fmt.Fprintln(out)
	}

	stepsToRun := []*state.Step{target}
	if !onlyStep {
		stepsToRun = s.StepsUpTo(stepID)
	}

	for _, step := range stepsToRun {
		fmt.Fprintf(out, "--- %s ---\n", step.Name)
		passed, err := runStep(s, step, lang.Executable, out)
		if err != nil {
			return nil, err
		}
		if !passed {
			return &TestOutcome{
				FailedStep:   step,
				IsRegression: s.Progression.Progress[step.ID] == 1,
			}, nil
		}
	}

	outcome := &TestOutcome{Passed: true}
	s.CompleteStep(stepID)
	outcome.NextStep = s.NextStep(stepID)

	if err := s.SaveProgression(); err != nil {
		return outcome, err
	}
	return outcome, nil
}

// BuildTestCmd constructs an exec.Cmd that builds (if needed) and then runs all
// test scripts from the beginning up to and including stepID, chained with &&.
// Designed for tea.ExecProcess: the command inherits the terminal so its output
// flows naturally, and the exit code reflects whether all tests passed.
func BuildTestCmd(s *state.AppState, stepID, langOverride string) (*exec.Cmd, error) {
	_, lang, err := s.EffectiveLanguage(langOverride)
	if err != nil {
		return nil, err
	}

	stepsToRun := s.StepsUpTo(stepID)
	if stepsToRun == nil {
		return nil, fmt.Errorf("step %q not found", stepID)
	}

	executablePath := filepath.Join(s.ChallengeDir, lang.Executable)

	var parts []string
	if lang.Build != "" {
		parts = append(parts, lang.Build)
	}
	for _, step := range stepsToRun {
		scriptPath := filepath.Join(s.ChallengeDir, step.Test)
		parts = append(parts,
			fmt.Sprintf(`echo "--- %s ---"`, step.Name),
			fmt.Sprintf(`bash "%s"`, scriptPath),
		)
	}

	cmd := exec.Command("bash", "-c", strings.Join(parts, " && "))
	cmd.Dir = s.ChallengeDir
	cmd.Env = append(os.Environ(), fmt.Sprintf("PROGRAM=%s", executablePath))
	return cmd, nil
}

// runStep executes the test script for a single step without touching progression.
func runStep(s *state.AppState, step *state.Step, executableRelPath string, out io.Writer) (bool, error) {
	scriptPath := filepath.Join(s.ChallengeDir, step.Test)
	executablePath := filepath.Join(s.ChallengeDir, executableRelPath)

	cmd := exec.Command("bash", scriptPath)
	cmd.Dir = s.ChallengeDir
	cmd.Env = append(os.Environ(), fmt.Sprintf("PROGRAM=%s", executablePath))
	cmd.Stdout = out
	cmd.Stderr = out

	err := cmd.Run()
	if err != nil {
		var exitErr *exec.ExitError
		if errors.As(err, &exitErr) {
			return false, nil
		}
		return false, fmt.Errorf("error running test script: %w", err)
	}
	return true, nil
}
