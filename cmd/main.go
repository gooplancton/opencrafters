package main

import (
	"fmt"
	"os"

	"github.com/spf13/cobra"
)

var rootCmd = &cobra.Command{
	Use:   "opencrafters",
	Short: "Build your own <X> — a self-hosted, open source take on CodeCrafters",
	Long: `OpenCrafters runs CodeCrafters-style challenges on your own machine.

Courses use the CodeCrafters course-sdk format. Start the web app with
"opencrafters serve", pick a course and a language, clone the repository it
creates, and push your code: every git push runs the tests and streams the
results back to your terminal and the browser.`,
	SilenceUsage:  true,
	SilenceErrors: true,
}

func main() {
	rootCmd.AddCommand(serveCmd, testCmd, submitCmd, hookCmd, courseCmd)
	if err := rootCmd.Execute(); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}
