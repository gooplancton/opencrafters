package main

import (
	"context"
	"fmt"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"

	"github.com/spf13/cobra"

	"opencrafters/internal/course"
	"opencrafters/internal/paths"
	"opencrafters/internal/server"
)

var (
	serveHost string
	servePort int
)

var serveCmd = &cobra.Command{
	Use:   "serve [course-dir...]",
	Short: "Start the web app and git server",
	Long: `Start the OpenCrafters web app and git server.

Courses are loaded from the directories given as arguments, from
$OPENCRAFTERS_HOME/courses (see "opencrafters course add"), and from the
current directory if it is inside a course.`,
	RunE: func(cmd *cobra.Command, args []string) error {
		exe, err := os.Executable()
		if err != nil {
			return err
		}
		exe, _ = filepath.EvalSymlinks(exe)

		dirs := append([]string(nil), args...)
		if len(args) == 0 {
			if dir, err := course.FindUp("."); err == nil {
				dirs = append(dirs, dir)
			}
		}

		srv, err := server.New(server.Config{
			Addr:       fmt.Sprintf("%s:%d", serveHost, servePort),
			CourseDirs: dirs,
			Executable: exe,
		})
		if err != nil {
			return err
		}

		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		defer stop()
		return srv.ListenAndServe(ctx, func(url string, courses []*course.Course, errs []error) {
			fmt.Printf("\n  \x1b[1mOpenCrafters\x1b[0m is running at \x1b[36m%s\x1b[0m\n\n", url)
			fmt.Printf("  Data directory: %s\n", paths.Home())
			if len(courses) == 0 {
				fmt.Printf("\n  \x1b[33mNo courses loaded.\x1b[0m Pass a course directory, e.g.\n    opencrafters serve examples/calculator\n")
			} else {
				fmt.Printf("\n  Courses:\n")
				for _, c := range courses {
					fmt.Printf("    • %s \x1b[2m(%s, %d stages)\x1b[0m\n", c.Name, c.Dir, len(c.Stages))
				}
			}
			for _, e := range errs {
				fmt.Printf("  \x1b[31m!\x1b[0m %v\n", e)
			}
			fmt.Println()
		})
	},
}

func init() {
	serveCmd.Flags().StringVar(&serveHost, "host", "127.0.0.1", "interface to listen on")
	serveCmd.Flags().IntVarP(&servePort, "port", "p", 4000, "port to listen on")
}
