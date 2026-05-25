package main

import (
	"fmt"

	"github.com/spf13/cobra"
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

		lang := args[0]
		if _, ok := s.Config.Languages[lang]; !ok {
			return fmt.Errorf("language %q is not supported by this challenge", lang)
		}

		s.Progression.PreferredLanguage = lang
		if err := s.SaveProgression(); err != nil {
			return err
		}

		fmt.Printf("Preferred language set to %q\n", lang)
		return nil
	},
}
