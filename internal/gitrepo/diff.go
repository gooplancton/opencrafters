package gitrepo

import (
	"bytes"
	"fmt"
	"os/exec"
	"regexp"
	"strconv"
	"strings"
)

// FileChange is a file that differs between two commits.
type FileChange struct {
	Path    string
	Added   int
	Removed int
	Binary  bool
	Deleted bool
}

// Line is one line of a file as it changed between two commits.
type Line struct {
	Number int    `json:"number,omitempty"` // line number in the newer commit; 0 for removed lines
	Kind   string `json:"kind,omitempty"`   // "added", "removed" or "" (unchanged)
	Text   string `json:"text"`
}

// gitRaw is git without trimming, for output where whitespace matters.
func gitRaw(bareDir string, args ...string) (string, error) {
	cmd := exec.Command("git", append([]string{"--git-dir", bareDir, "--literal-pathspecs"}, args...)...)
	var stderr bytes.Buffer
	cmd.Stderr = &stderr
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("git %s: %v: %s", args[0], err, strings.TrimSpace(stderr.String()))
	}
	return string(out), nil
}

// Head returns the commit at the tip of the default branch.
func Head(bareDir string) (string, error) {
	return git("", "--git-dir", bareDir, "rev-parse", "--verify", "refs/heads/"+DefaultBranch)
}

// HasCommit reports whether the repository still holds commit.
func HasCommit(bareDir, commit string) bool {
	_, err := git("", "--git-dir", bareDir, "cat-file", "-e", commit+"^{commit}")
	return err == nil
}

// FirstCommit returns the starter code commit that commit descends from.
func FirstCommit(bareDir, commit string) (string, error) {
	out, err := git("", "--git-dir", bareDir, "rev-list", "--max-parents=0", commit)
	if err != nil {
		return "", err
	}
	roots := strings.Fields(out)
	if len(roots) == 0 {
		return "", fmt.Errorf("%s has no first commit", commit)
	}
	return roots[len(roots)-1], nil
}

// ChangedFiles lists the files that differ between base and commit.
func ChangedFiles(bareDir, base, commit string) ([]FileChange, error) {
	out, err := gitRaw(bareDir, "diff", "--no-ext-diff", "--no-renames", "--numstat", "-z", base, commit)
	if err != nil {
		return nil, err
	}
	var files []FileChange
	for _, rec := range strings.Split(strings.TrimSuffix(out, "\x00"), "\x00") {
		parts := strings.SplitN(rec, "\t", 3)
		if len(parts) != 3 {
			continue
		}
		f := FileChange{Path: parts[2], Binary: parts[0] == "-"}
		f.Added, _ = strconv.Atoi(parts[0])
		f.Removed, _ = strconv.Atoi(parts[1])
		f.Deleted = !IsFile(bareDir, commit, f.Path)
		files = append(files, f)
	}
	return files, nil
}

// IsFile reports whether path is a file in commit.
func IsFile(bareDir, commit, path string) bool {
	kind, err := git("", "--git-dir", bareDir, "cat-file", "-t", commit+":"+path)
	return err == nil && kind == "blob"
}

// AnnotatedFile returns every line of path at commit, marking the lines added
// since base and interleaving the ones removed since then.
func AnnotatedFile(bareDir, base, commit, path string) ([]Line, error) {
	diff, err := gitRaw(bareDir, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U10000000", base, commit, "--", path)
	if err != nil {
		return nil, err
	}
	var lines []Line
	n := 0
	if _, hunk, ok := strings.Cut(diff, "\n@@ "); ok {
		_, body, _ := strings.Cut(hunk, "\n") // drop the rest of the @@ line
		for _, l := range strings.Split(strings.TrimSuffix(body, "\n"), "\n") {
			switch {
			case strings.HasPrefix(l, "+"):
				n++
				lines = append(lines, Line{Number: n, Kind: "added", Text: l[1:]})
			case strings.HasPrefix(l, "-"):
				lines = append(lines, Line{Kind: "removed", Text: l[1:]})
			case strings.HasPrefix(l, " "):
				n++
				lines = append(lines, Line{Number: n, Text: l[1:]})
			}
		}
		return lines, nil
	}

	// Unchanged (or binary, or empty): show the file as it is.
	if !IsFile(bareDir, commit, path) {
		return nil, fmt.Errorf("%s is not a file in commit %.7s", path, commit)
	}
	content, err := gitRaw(bareDir, "cat-file", "blob", commit+":"+path)
	if err != nil {
		return nil, err
	}
	if strings.Contains(content, "\x00") {
		return nil, fmt.Errorf("%s is a binary file", path)
	}
	if content == "" {
		return nil, nil
	}
	for _, l := range strings.Split(strings.TrimSuffix(content, "\n"), "\n") {
		n++
		lines = append(lines, Line{Number: n, Text: l})
	}
	return lines, nil
}

var hunkRE = regexp.MustCompile(`(?m)^@@ -(\d+)(?:,(\d+))? `)

// LinesChanged reports whether lines start..end of path at commit were edited
// or removed by the time of the later commit.
func LinesChanged(bareDir, commit, later, path string, start, end int) (bool, error) {
	diff, err := gitRaw(bareDir, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0", commit, later, "--", path)
	if err != nil {
		return false, err
	}
	for _, m := range hunkRE.FindAllStringSubmatch(diff, -1) {
		first, _ := strconv.Atoi(m[1])
		count := 1
		if m[2] != "" {
			count, _ = strconv.Atoi(m[2])
		}
		if count == 0 { // pure insertion after line first
			if first >= start && first < end {
				return true, nil
			}
			continue
		}
		if first <= end && first+count-1 >= start {
			return true, nil
		}
	}
	return false, nil
}
