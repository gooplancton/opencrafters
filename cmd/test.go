package main

import (
	"bytes"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"github.com/spf13/cobra"

	"opencrafters/internal/archive"
	"opencrafters/internal/gitrepo"
	"opencrafters/internal/paths"
	"opencrafters/internal/server"
)

var testPrevious bool

var testCmd = &cobra.Command{
	Use:   "test",
	Short: "Test your code (including uncommitted changes) without submitting it",
	Long: `Run the tests for your current stage against the code in your working
directory, including uncommitted changes. Progress is not recorded: use
"opencrafters submit" (or git push) when the tests pass.`,
	RunE: func(cmd *cobra.Command, args []string) error {
		root, err := gitOutput("", "rev-parse", "--show-toplevel")
		if err != nil {
			return fmt.Errorf("run this from inside your OpenCrafters repository")
		}
		base, repoID, err := remoteRepo(root)
		if err != nil {
			return err
		}

		files, err := gitOutput(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
		if err != nil {
			return err
		}
		var tarball bytes.Buffer
		if err := archive.WriteTarGz(&tarball, root, strings.Split(strings.Trim(files, "\x00"), "\x00")); err != nil {
			return err
		}

		u := fmt.Sprintf("%s/api/repos/%s/test-runs", base, repoID)
		if testPrevious {
			u += "?previous=1"
		}
		fmt.Println("Initiating test run...")
		resp, err := http.Post(u, "application/gzip", &tarball)
		if err != nil {
			return fmt.Errorf("could not reach the OpenCrafters server at %s: %w", base, err)
		}
		defer resp.Body.Close()
		if resp.StatusCode != http.StatusOK {
			msg, _ := io.ReadAll(resp.Body)
			return fmt.Errorf("server returned %s: %s", resp.Status, strings.TrimSpace(string(msg)))
		}
		fmt.Println()
		if _, err := io.Copy(newTerminalWriter(os.Stdout), resp.Body); err != nil {
			return err
		}
		if resp.Trailer.Get(server.StatusTrailer) != "passed" {
			os.Exit(1)
		}
		return nil
	},
}

var submitCmd = &cobra.Command{
	Use:   "submit",
	Short: "Commit your changes and push them to run the tests",
	RunE: func(cmd *cobra.Command, args []string) error {
		root, err := gitOutput("", "rev-parse", "--show-toplevel")
		if err != nil {
			return fmt.Errorf("run this from inside your OpenCrafters repository")
		}
		if _, _, err := remoteRepo(root); err != nil {
			return err
		}
		if err := gitRun(root, "add", "--all"); err != nil {
			return err
		}
		if status, _ := gitOutput(root, "status", "--porcelain"); status != "" {
			fmt.Println("Committing changes...")
			if err := gitRun(root, "commit", "--quiet", "-m", "opencrafters submit [skip ci]"); err != nil {
				return err
			}
		} else {
			fmt.Println("No changes to commit.")
		}
		fmt.Println("Pushing changes to OpenCrafters...")
		return gitRun(root, "push", "--quiet", "origin", "HEAD:"+gitrepo.DefaultBranch)
	},
}

func init() {
	testCmd.Flags().BoolVar(&testPrevious, "previous", false, "also run the tests for previous stages")
}

// remoteRepo works out the server URL and repository id from the origin remote,
// which is either http://host/git/<id>.git or a path to <home>/repos/<id>.git.
func remoteRepo(root string) (base, id string, err error) {
	origin, err := gitOutput(root, "remote", "get-url", "origin")
	if err != nil {
		return "", "", fmt.Errorf("this repository has no origin remote; clone it from the OpenCrafters web app")
	}
	if u, perr := url.Parse(origin); perr == nil && (u.Scheme == "http" || u.Scheme == "https") {
		dir, file := filepath.Split(u.Path)
		if strings.HasSuffix(strings.TrimSuffix(dir, "/"), "/git") && strings.HasSuffix(file, ".git") {
			base = u.Scheme + "://" + u.Host + strings.TrimSuffix(strings.TrimSuffix(dir, "/"), "/git")
			return base, strings.TrimSuffix(file, ".git"), nil
		}
	}
	path := strings.TrimPrefix(origin, "file://")
	if filepath.Dir(filepath.Clean(path)) == filepath.Join(paths.Home(), "repos") {
		info, err := server.ReadInfo()
		if err != nil {
			return "", "", err
		}
		return info.URL, strings.TrimSuffix(filepath.Base(path), ".git"), nil
	}
	return "", "", fmt.Errorf("origin (%s) is not an OpenCrafters repository", origin)
}

func gitOutput(dir string, args ...string) (string, error) {
	cmd := exec.Command("git", args...)
	cmd.Dir = dir
	out, err := cmd.Output()
	return strings.TrimSpace(string(out)), err
}

func gitRun(dir string, args ...string) error {
	cmd := exec.Command("git", args...)
	cmd.Dir = dir
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	return cmd.Run()
}
