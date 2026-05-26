package main

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"
	"opencrafters/internal/tui"
)

var rootCmd = &cobra.Command{
	Use:   "opencrafters",
	Short: "A CLI for coding challenges",
	RunE: func(cmd *cobra.Command, args []string) error {
		return tui.Start()
	},
}

func main() {
	rootCmd.AddCommand(testCmd, infoCmd, setLanguageCmd)
	if err := rootCmd.Execute(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
