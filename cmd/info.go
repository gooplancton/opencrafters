package main

import (
	"fmt"
	"strings"

	"github.com/spf13/cobra"
	"opencrafters/internal/state"
)

var infoCmd = &cobra.Command{
	Use:   "info [--step step-id]",
	Short: "Display information about a challenge step",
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

		fmt.Printf("=== %s ===\n", step.Name)
		fmt.Printf("Difficulty: %s (%d/5)\n\n", difficultyStars(step.Difficulty), step.Difficulty)
		fmt.Println(strings.TrimSpace(step.Description))

		if len(step.Hints) > 0 {
			fmt.Println("\nHints:")
			for i, hint := range step.Hints {
				fmt.Printf("  %d. %s\n", i+1, hint)
			}
		}

		return nil
	},
}

func difficultyStars(d int) string {
	if d < 1 {
		d = 1
	}
	if d > 5 {
		d = 5
	}
	return strings.Repeat("★", d) + strings.Repeat("☆", 5-d)
}

func init() {
	infoCmd.Flags().StringVar(&testStepFlag, "step", "", "step ID to display (defaults to current step)")
}
