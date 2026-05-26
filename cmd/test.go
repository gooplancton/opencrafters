package main

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"
	"opencrafters/internal/actions"
	"opencrafters/internal/state"
)

var (
	testStepFlag string
	testLangFlag string
	testOnlyFlag bool
)

var testCmd = &cobra.Command{
	Use:   "test [--step step-id] [--language language] [--only]",
	Short: "Run tests for the current step (and all prior steps by default)",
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

		langName, _, err := s.EffectiveLanguage(testLangFlag)
		if err != nil {
			return err
		}

		if testOnlyFlag {
			fmt.Printf("Testing: %s  [language: %s]\n\n", step.Name, langName)
		} else {
			fmt.Printf("Testing up to: %s  [language: %s]\n\n", step.Name, langName)
		}

		outcome, err := actions.RunTest(s, stepID, testLangFlag, os.Stdout, testOnlyFlag)
		if err != nil {
			return err
		}

		fmt.Println()
		if !outcome.Passed {
			if outcome.IsRegression {
				fmt.Printf("Regression detected in %q! Fix it before moving on.\n", outcome.FailedStep.Name)
			} else {
				fmt.Println("Tests failed. Keep trying!")
			}
			return nil
		}

		if outcome.NextStep != nil {
			fmt.Printf("Step complete! Next up: %s\n", outcome.NextStep.Name)
		} else {
			fmt.Println("Step complete! You've finished the challenge!")
		}
		return nil
	},
}

func init() {
	testCmd.Flags().StringVar(&testStepFlag, "step", "", "step ID to test up to (defaults to current step)")
	testCmd.Flags().StringVar(&testLangFlag, "language", "", "language to use (defaults to preferred language)")
	testCmd.Flags().BoolVar(&testOnlyFlag, "only", false, "test only the specified step, skipping regression checks")
}
