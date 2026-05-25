package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"

	"github.com/spf13/cobra"
	"opencrafters/internal/state"
)

var (
	testStepFlag string
	testLangFlag string
)

var testCmd = &cobra.Command{
	Use:   "test [--step step-id] [--language language]",
	Short: "Run tests for the current (or specified) step",
	RunE: func(cmd *cobra.Command, args []string) error {
		s, err := state.Load()
		if err != nil {
			return err
		}

		stepID := testStepFlag
		if stepID == "" {
			stepID = s.Progression.CurrentStep
		}
		step := s.StepByID(stepID)
		if step == nil {
			return fmt.Errorf("step %q not found", stepID)
		}

		langName, lang, err := s.EffectiveLanguage(testLangFlag)
		if err != nil {
			return err
		}

		fmt.Printf("Testing step: %s  [language: %s]\n\n", step.Name, langName)

		if lang.Build != "" {
			fmt.Println("Building...")
			buildCmd := exec.Command("sh", "-c", lang.Build)
			buildCmd.Dir = s.ChallengeDir
			buildCmd.Stdout = os.Stdout
			buildCmd.Stderr = os.Stderr
			if err := buildCmd.Run(); err != nil {
				return fmt.Errorf("build failed: %w", err)
			}
			fmt.Println()
		}

		scriptPath := filepath.Join(s.ChallengeDir, step.Test)
		executablePath := filepath.Join(s.ChallengeDir, lang.Executable)

		runCmd := exec.Command("bash", scriptPath)
		runCmd.Dir = s.ChallengeDir
		runCmd.Env = append(os.Environ(), fmt.Sprintf("PROGRAM=%s", executablePath))
		runCmd.Stdout = os.Stdout
		runCmd.Stderr = os.Stderr

		runErr := runCmd.Run()
		fmt.Println()

		if runErr != nil {
			var exitErr *exec.ExitError
			if errors.As(runErr, &exitErr) {
				fmt.Println("Tests failed. Keep trying!")
				return nil
			}
			return fmt.Errorf("error running test script: %w", runErr)
		}

		s.CompleteStep(stepID)
		next := s.NextStep(stepID)
		if next != nil {
			fmt.Printf("Step complete! Next up: %s\n", next.Name)
		} else {
			fmt.Println("Step complete! You've finished the challenge!")
		}

		return s.SaveProgression()
	},
}

func init() {
	testCmd.Flags().StringVar(&testStepFlag, "step", "", "step ID to test (defaults to current step)")
	testCmd.Flags().StringVar(&testLangFlag, "language", "", "language to use (defaults to preferred language)")
}
