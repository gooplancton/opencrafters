package main

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"
)

var rootCmd = &cobra.Command{
	Use:   "opencrafters",
	Short: "A CLI for coding challenges",
}

func main() {
	rootCmd.AddCommand(testCmd, infoCmd, setLanguageCmd)
	if err := rootCmd.Execute(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
