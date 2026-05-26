package main

import (
	"fmt"

	"github.com/spf13/cobra"
	"opencrafters/internal/actions"
	"opencrafters/internal/state"
)

var setLanguageCmd = &cobra.Command{
	Use:   "set-language <language>",
	Short: "Set the preferred language for this challenge",
	Args:  cobra.ExactArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		s, err := state.Load()
		if err != nil {
			return err
		}

		if err := actions.SetLanguage(s, args[0]); err != nil {
			return err
		}

		fmt.Printf("Preferred language set to %q\n", args[0])
		return nil
	},
}
