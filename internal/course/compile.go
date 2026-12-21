package course

import (
	"bytes"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"gopkg.in/yaml.v3"
)

// StarterAttributes reads starter_templates/<lang>/config.yml "attributes".
func (c *Course) StarterAttributes(lang string) (map[string]any, error) {
	path := filepath.Join(c.Dir, "starter_templates", lang, "config.yml")
	data, err := os.ReadFile(path)
	if os.IsNotExist(err) {
		return map[string]any{}, nil
	}
	if err != nil {
		return nil, err
	}
	var cfg struct {
		Attributes map[string]any `yaml:"attributes"`
	}
	if err := yaml.Unmarshal(data, &cfg); err != nil {
		return nil, fmt.Errorf("invalid %s: %w", path, err)
	}
	if cfg.Attributes == nil {
		cfg.Attributes = map[string]any{}
	}
	return cfg.Attributes, nil
}

type starterFile struct {
	rel     string
	sources []string // absolute template paths; >1 only for merged .gitignore
}

// CompileStarter renders starter_templates/{all,<lang>}/code into destDir,
// the way `course-sdk compile` produces compiled_starters/<lang>:
//
//   - .md/.yml/.yaml files are rendered as mustache templates
//   - a .gitignore present in both "all" and the language is concatenated
//   - your_program.sh is generated from .codecrafters/compile.sh + run.sh
func (c *Course) CompileStarter(lang, destDir string) error {
	langDir := c.StarterTemplateDir(lang)
	if !isDir(langDir) {
		return fmt.Errorf("no starter templates for %s (expected %s)", lang, langDir)
	}
	attrs, err := c.StarterAttributes(lang)
	if err != nil {
		return err
	}
	ctx := c.TemplateContext(lang)
	for k, v := range attrs {
		ctx[k] = v
	}

	global, err := listFiles(filepath.Join(c.Dir, "starter_templates", "all", "code"))
	if err != nil {
		return err
	}
	local, err := listFiles(langDir)
	if err != nil {
		return err
	}
	files := map[string]*starterFile{}
	for rel, abs := range global {
		files[rel] = &starterFile{rel: rel, sources: []string{abs}}
	}
	for rel, abs := range local {
		if f, ok := files[rel]; ok {
			if rel != ".gitignore" {
				return fmt.Errorf("%s exists in both starter_templates/all and starter_templates/%s", rel, lang)
			}
			f.sources = append(f.sources, abs)
			continue
		}
		files[rel] = &starterFile{rel: rel, sources: []string{abs}}
	}

	for key, value := range attrs {
		if s, ok := value.(string); ok && strings.HasSuffix(key, "_file") {
			if _, exists := files[s]; !exists {
				return fmt.Errorf("template attribute %s references %s, which doesn't exist in the starter repository", key, s)
			}
		}
	}

	if err := os.RemoveAll(destDir); err != nil {
		return err
	}
	for _, f := range files {
		var parts [][]byte
		for _, src := range f.sources {
			b, err := os.ReadFile(src)
			if err != nil {
				return err
			}
			parts = append(parts, b)
		}
		contents := bytes.Join(parts, []byte("\n"))
		switch strings.ToLower(filepath.Ext(f.rel)) {
		case ".md", ".yml", ".yaml":
			rendered, err := RenderTemplate(string(contents), ctx)
			if err != nil {
				return fmt.Errorf("rendering %s: %w", f.rel, err)
			}
			contents = []byte(rendered)
		}
		fi, err := os.Stat(f.sources[0])
		if err != nil {
			return err
		}
		dest := filepath.Join(destDir, f.rel)
		if err := os.MkdirAll(filepath.Dir(dest), 0o755); err != nil {
			return err
		}
		if err := os.WriteFile(dest, contents, fi.Mode().Perm()); err != nil {
			return err
		}
		if err := os.Chmod(dest, fi.Mode().Perm()); err != nil {
			return err
		}
	}
	return writeYourProgramScript(destDir)
}

func listFiles(root string) (map[string]string, error) {
	out := map[string]string{}
	if !isDir(root) {
		return out, nil
	}
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			return nil
		}
		if _, err := os.Stat(path); err != nil { // skip broken symlinks
			return nil
		}
		rel, _ := filepath.Rel(root, path)
		out[filepath.ToSlash(rel)] = path
		return nil
	})
	return out, err
}

// writeYourProgramScript generates your_program.sh, which players use to run
// their program locally, from .codecrafters/compile.sh and run.sh.
func writeYourProgramScript(dir string) error {
	compilePath := filepath.Join(dir, ".codecrafters", "compile.sh")
	runPath := filepath.Join(dir, ".codecrafters", "run.sh")
	outPath := filepath.Join(dir, "your_program.sh")

	if _, err := os.Stat(outPath); err == nil {
		return fmt.Errorf("your_program.sh must not be part of the starter templates; it is generated from .codecrafters/run.sh")
	}
	runScript, err := os.ReadFile(runPath)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil {
		return err
	}

	sections := []string{`#!/bin/sh
#
# Use this script to run your program LOCALLY.
#
# Note: Changing this script WILL NOT affect how OpenCrafters runs your program.
#
# Learn more: https://github.com/gooplancton/opencrafters#program-interface`,
		"set -e # Exit early if any commands fail",
	}
	if compileScript, err := os.ReadFile(compilePath); err == nil {
		if body := minifyScript(string(compileScript)); body != "" {
			sections = append(sections, `# Copied from .codecrafters/compile.sh
#
# - Edit this to change how your program compiles locally
# - Edit .codecrafters/compile.sh to change how your program compiles remotely
(
  cd "$(dirname "$0")" # Ensure compile steps are run within the repository directory
`+indent(body, "  ")+`
)`)
		}
	}
	sections = append(sections, `# Copied from .codecrafters/run.sh
#
# - Edit this to change how your program runs locally
# - Edit .codecrafters/run.sh to change how your program runs remotely
`+minifyScript(string(runScript)))

	return os.WriteFile(outPath, []byte(strings.Join(sections, "\n\n")+"\n"), 0o755)
}

func minifyScript(s string) string {
	var out []string
	for _, line := range strings.Split(s, "\n") {
		t := strings.TrimSpace(line)
		if t == "" || strings.HasPrefix(line, "#") || strings.HasPrefix(t, "set -e") {
			continue
		}
		out = append(out, line)
	}
	return strings.Join(out, "\n")
}

func indent(s, prefix string) string {
	lines := strings.Split(s, "\n")
	for i := range lines {
		lines[i] = prefix + lines[i]
	}
	return strings.Join(lines, "\n")
}

// CompileFirstStageSolution derives solutions/<lang>/01-<slug>/code from the
// compiled starter by deleting the "You can use print" debug line and
// uncommenting the block after the "Uncomment the" marker.
func (c *Course) CompileFirstStageSolution(lang string) (string, error) {
	starter := c.CompiledStarterDir(lang)
	if !isDir(starter) {
		return "", fmt.Errorf("compile the starter for %s first", lang)
	}
	dest := filepath.Join(c.SolutionsDir(lang), c.Stages[0].SolutionDir(), "code")
	if err := os.RemoveAll(dest); err != nil {
		return "", err
	}
	if err := CopyDir(starter, dest); err != nil {
		return "", err
	}

	l := LookupLanguage(lang)
	comment := regexp.MustCompile(l.Comment)
	changed := false
	err := filepath.WalkDir(dest, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			switch d.Name() {
			case ".git", "node_modules", "target", "build", "zig-out", ".venv":
				return filepath.SkipDir
			}
			return nil
		}
		if filepath.Ext(path) != "."+l.Extension {
			return nil
		}
		raw, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		src := string(raw)
		if c.Slug != "shell" {
			src = removeDebugLine(src)
		}
		src = Uncomment(src, comment)
		if src != string(raw) {
			changed = true
			return os.WriteFile(path, []byte(src), d.Type().Perm()|0o644)
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	if !changed {
		return "", fmt.Errorf("no %q marker found in the %s starter code", "Uncomment the", lang)
	}
	return dest, nil
}

var debugLineMarker = regexp.MustCompile(`You can use print`)
var uncommentMarker = regexp.MustCompile(`Uncomment the`)

func removeDebugLine(src string) string {
	lines := strings.Split(src, "\n")
	for i, line := range lines {
		if !debugLineMarker.MatchString(line) {
			continue
		}
		end := i + 2
		if end < len(lines) && strings.TrimSpace(lines[end]) == "" {
			end++
		}
		if end > len(lines) {
			end = len(lines)
		}
		return strings.Join(append(lines[:i:i], lines[end:]...), "\n")
	}
	return src
}

// Uncomment removes every comment line containing "Uncomment the" and
// uncomments the contiguous block of comment lines that follows it.
func Uncomment(src string, comment *regexp.Regexp) string {
	lines := strings.Split(src, "\n")
	var out []string
	for i := 0; i < len(lines); i++ {
		line := lines[i]
		if !(comment.MatchString(line) && uncommentMarker.MatchString(line)) {
			out = append(out, line)
			continue
		}
		j := i + 1
		for ; j < len(lines) && comment.MatchString(lines[j]); j++ {
			m := comment.FindStringSubmatch(lines[j])
			code := strings.Join(m[1:], "")
			if strings.TrimSpace(code) == "" {
				code = ""
			}
			out = append(out, strings.TrimRight(code, " \t"))
		}
		i = j - 1
	}
	return strings.Join(out, "\n")
}

// CopyDir recursively copies src to dst, preserving file modes.
func CopyDir(src, dst string) error {
	return filepath.WalkDir(src, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, path)
		target := filepath.Join(dst, rel)
		info, err := d.Info()
		if err != nil {
			return err
		}
		if d.IsDir() {
			if d.Name() == ".git" && path != src {
				return filepath.SkipDir
			}
			return os.MkdirAll(target, info.Mode().Perm()|0o700)
		}
		if info.Mode()&os.ModeSymlink != 0 {
			link, err := os.Readlink(path)
			if err != nil {
				return err
			}
			return os.Symlink(link, target)
		}
		in, err := os.Open(path)
		if err != nil {
			return err
		}
		defer in.Close()
		out, err := os.OpenFile(target, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, info.Mode().Perm())
		if err != nil {
			return err
		}
		if _, err := io.Copy(out, in); err != nil {
			out.Close()
			return err
		}
		return out.Close()
	})
}
