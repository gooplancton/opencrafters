// Package paths locates OpenCrafters' data directory.
package paths

import (
	"os"
	"path/filepath"
)

// Home is where OpenCrafters keeps repositories, logs, testers and installed
// courses: $OPENCRAFTERS_HOME, or ~/.opencrafters.
func Home() string {
	if h := os.Getenv("OPENCRAFTERS_HOME"); h != "" {
		return h
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return ".opencrafters"
	}
	return filepath.Join(home, ".opencrafters")
}

// CoursesDir holds courses installed with `opencrafters course add`.
func CoursesDir() string { return filepath.Join(Home(), "courses") }
