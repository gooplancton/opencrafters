package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"

	"github.com/spf13/cobra"

	"opencrafters/internal/server"
)

var (
	reviewLatest bool
	reviewGlobal bool
)

var reviewCmd = &cobra.Command{
	Use:   "review",
	Short: "Get AI feedback on a stage you've solved",
	Long: `Get feedback on your solution to a completed stage, like a pull request review.

An AI coding tool writes the review, so the usual way in is to type
/opencrafters-review in Claude Code, inside your repository. With another tool,
ask it to run "opencrafters review context" and follow what it prints.

The feedback appears on the stage's "AI feedback" page in the web app.`,
}

var reviewContextCmd = &cobra.Command{
	Use:   "context [stage]",
	Short: "Print what an AI needs to review a stage (default: the last one you completed)",
	Args:  cobra.MaximumNArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		body, err := reviewRequest(http.MethodGet, stageArg(args), "review-context", nil)
		if err != nil {
			return err
		}
		_, err = os.Stdout.Write(body)
		return err
	},
}

var reviewCodeCmd = &cobra.Command{
	Use:   "code <stage> <path>",
	Short: "Print a file as it was when you solved a stage, with line numbers and change marks",
	Args:  cobra.ExactArgs(2),
	RunE: func(cmd *cobra.Command, args []string) error {
		q := url.Values{"path": {args[1]}}
		if reviewLatest {
			q.Set("latest", "1")
		}
		body, err := reviewRequest(http.MethodGet, args[0], "review-code?"+q.Encode(), nil)
		if err != nil {
			return err
		}
		_, err = os.Stdout.Write(body)
		return err
	},
}

var reviewSubmitCmd = &cobra.Command{
	Use:   "submit <stage> <file>",
	Short: "Post a review from a JSON file, then delete the file",
	Args:  cobra.ExactArgs(2),
	RunE: func(cmd *cobra.Command, args []string) error {
		review, err := os.ReadFile(args[1])
		if err != nil {
			return err
		}
		body, err := reviewRequest(http.MethodPost, args[0], "reviews", bytes.NewReader(review))
		if err != nil {
			return err
		}
		if err := os.Remove(args[1]); err != nil {
			fmt.Fprintln(os.Stderr, "warning:", err)
		}
		var posted struct {
			Comments int    `json:"comments"`
			URL      string `json:"url"`
		}
		if err := json.Unmarshal(body, &posted); err != nil {
			return err
		}
		noun := "comments"
		if posted.Comments == 1 {
			noun = "comment"
		}
		fmt.Printf("Review posted with %d %s: %s\n", posted.Comments, noun, posted.URL)
		return nil
	},
}

var reviewInstallCmd = &cobra.Command{
	Use:   "install",
	Short: "Add the /opencrafters-review command to this repository",
	Long: `Add the /opencrafters-review command for Claude Code to this repository. New
repositories already have it: this is for ones created by an older version.`,
	Args: cobra.NoArgs,
	RunE: func(cmd *cobra.Command, args []string) error {
		var root string
		var err error
		if reviewGlobal {
			root, err = os.UserHomeDir()
		} else if root, err = gitOutput("", "rev-parse", "--show-toplevel"); err != nil {
			err = fmt.Errorf("run this from inside your OpenCrafters repository, or pass --global")
		} else {
			_, _, err = remoteRepo(root)
		}
		if err != nil {
			return err
		}
		path := filepath.Join(root, server.ReviewCommandPath)
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			return err
		}
		if err := os.WriteFile(path, []byte(server.ReviewCommand), 0o644); err != nil {
			return err
		}
		fmt.Printf("Wrote %s\nRestart Claude Code if it's open, then type /opencrafters-review.\n", path)
		return nil
	},
}

func init() {
	reviewCodeCmd.Flags().BoolVar(&reviewLatest, "latest", false, "show your newest push instead of the one that solved the stage")
	reviewInstallCmd.Flags().BoolVar(&reviewGlobal, "global", false, "install it for all your repositories, in ~/.claude")
	reviewCmd.AddCommand(reviewContextCmd, reviewCodeCmd, reviewSubmitCmd, reviewInstallCmd)
}

func stageArg(args []string) string {
	if len(args) == 0 || args[0] == "" {
		return "latest"
	}
	return args[0]
}

// reviewRequest calls <server>/api/repos/<id>/stages/<stage>/<endpoint> for the current repository.
func reviewRequest(method, stage, endpoint string, body io.Reader) ([]byte, error) {
	root, err := gitOutput("", "rev-parse", "--show-toplevel")
	if err != nil {
		return nil, fmt.Errorf("run this from inside your OpenCrafters repository")
	}
	base, repoID, err := remoteRepo(root)
	if err != nil {
		return nil, err
	}
	u := fmt.Sprintf("%s/api/repos/%s/stages/%s/%s", base, repoID, url.PathEscape(stage), endpoint)
	req, err := http.NewRequest(method, u, body)
	if err != nil {
		return nil, err
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("could not reach the OpenCrafters server at %s (start it with `opencrafters serve`): %w", base, err)
	}
	defer resp.Body.Close()
	out, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}
	if resp.StatusCode >= 300 {
		var e struct {
			Error string `json:"error"`
		}
		if json.Unmarshal(out, &e) == nil && e.Error != "" {
			return nil, fmt.Errorf("%s", e.Error)
		}
		return nil, fmt.Errorf("server returned %s: %s", resp.Status, strings.TrimSpace(string(out)))
	}
	return out, nil
}
