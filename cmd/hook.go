package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/spf13/cobra"

	"opencrafters/internal/gitrepo"
	"opencrafters/internal/server"
)

var hookCmd = &cobra.Command{
	Use:    "hook",
	Short:  "Git hooks installed in OpenCrafters repositories",
	Hidden: true,
}

var postReceiveCmd = &cobra.Command{
	Use:   "post-receive",
	Short: "Run tests for a push (called by git)",
	RunE: func(cmd *cobra.Command, args []string) error {
		// git runs hooks of a bare repository from inside it: <home>/repos/<id>.git
		cwd, err := os.Getwd()
		if err != nil {
			return err
		}
		repoID := strings.TrimSuffix(filepath.Base(cwd), ".git")

		var commit string
		scanner := bufio.NewScanner(os.Stdin)
		for scanner.Scan() {
			fields := strings.Fields(scanner.Text())
			if len(fields) != 3 {
				continue
			}
			newRev, ref := fields[1], fields[2]
			if strings.Trim(newRev, "0") == "" {
				continue // branch deleted
			}
			if ref == "refs/heads/"+gitrepo.DefaultBranch {
				commit = newRev
			} else {
				fmt.Printf("\x1b[2mOpenCrafters only tests pushes to %s; ignoring %s.\x1b[0m\n", gitrepo.DefaultBranch, ref)
			}
		}
		if commit == "" {
			return nil
		}

		info, err := server.ReadInfo()
		if err != nil {
			fmt.Println(err)
			return nil
		}
		body, _ := json.Marshal(map[string]string{"commit": commit})
		resp, err := http.Post(info.URL+"/api/repos/"+repoID+"/submissions", "application/json", bytes.NewReader(body))
		if err != nil {
			fmt.Printf("Could not reach the OpenCrafters server at %s: %v\n", info.URL, err)
			return nil
		}
		defer resp.Body.Close()
		_, _ = io.Copy(newTerminalWriter(os.Stdout), resp.Body)
		return nil // the push itself always succeeds, like on CodeCrafters
	},
}

func init() {
	hookCmd.AddCommand(postReceiveCmd)
}
