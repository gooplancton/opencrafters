package install

import (
	"crypto/sha256"
	"encoding/hex"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"opencrafters/examples"
	"opencrafters/internal/course"
	"opencrafters/internal/paths"
)

// ExampleDirs returns the example courses to serve: the examples/ directory
// of the current checkout if there is one (so edits show up live), otherwise
// the copies embedded in the binary, unpacked into $OPENCRAFTERS_HOME/examples.
func ExampleDirs() ([]string, error) {
	if dirs := checkoutExamples(); len(dirs) > 0 {
		return dirs, nil
	}
	return unpackExamples()
}

// checkoutExamples finds an examples/ directory with courses in the current
// directory or one of its parents.
func checkoutExamples() []string {
	dir, err := os.Getwd()
	if err != nil {
		return nil
	}
	for {
		if dirs := courseDirs(filepath.Join(dir, "examples")); len(dirs) > 0 {
			return dirs
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			return nil
		}
		dir = parent
	}
}

func courseDirs(root string) []string {
	entries, err := os.ReadDir(root)
	if err != nil {
		return nil
	}
	var dirs []string
	for _, e := range entries {
		dir := filepath.Join(root, e.Name())
		if _, err := os.Stat(filepath.Join(dir, course.DefinitionFile)); e.IsDir() && err == nil {
			dirs = append(dirs, dir)
		}
	}
	sort.Strings(dirs)
	return dirs
}

// unpackExamples writes the embedded courses to $OPENCRAFTERS_HOME/examples,
// replacing them whenever the embedded copies change.
func unpackExamples() ([]string, error) {
	dest := filepath.Join(paths.Home(), "examples")
	stamp := filepath.Join(dest, ".version")
	version, err := embeddedVersion()
	if err != nil {
		return nil, err
	}
	if current, err := os.ReadFile(stamp); err == nil && string(current) == version {
		return courseDirs(dest), nil
	}

	tmp := dest + ".partial"
	_ = os.RemoveAll(tmp)
	err = fs.WalkDir(examples.FS, ".", func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		target := filepath.Join(tmp, filepath.FromSlash(path))
		if d.IsDir() {
			return os.MkdirAll(target, 0o755)
		}
		data, err := examples.FS.ReadFile(path)
		if err != nil {
			return err
		}
		return os.WriteFile(target, data, fileMode(path, data))
	})
	if err != nil {
		return nil, err
	}
	if err := os.WriteFile(filepath.Join(tmp, ".version"), []byte(version), 0o644); err != nil {
		return nil, err
	}
	_ = os.RemoveAll(dest)
	if err := os.Rename(tmp, dest); err != nil {
		return nil, err
	}
	return courseDirs(dest), nil
}

// fileMode restores executable bits, which embedding drops: scripts (by
// extension or shebang) are executable.
func fileMode(path string, data []byte) os.FileMode {
	if strings.HasSuffix(path, ".sh") || strings.HasPrefix(string(data), "#!") {
		return 0o755
	}
	return 0o644
}

// embeddedVersion hashes every embedded file (paths and contents).
func embeddedVersion() (string, error) {
	h := sha256.New()
	err := fs.WalkDir(examples.FS, ".", func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return err
		}
		f, err := examples.FS.Open(path)
		if err != nil {
			return err
		}
		defer f.Close()
		io.WriteString(h, path+"\x00")
		_, err = io.Copy(h, f)
		return err
	})
	return hex.EncodeToString(h.Sum(nil)), err
}
