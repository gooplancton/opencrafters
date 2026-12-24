package course

import (
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// Language describes a programming language known to course-sdk.
type Language struct {
	Slug      string `json:"slug"`
	Name      string `json:"name"`
	Extension string `json:"-"` // code file extension, without the dot
	Comment   string `json:"-"` // regexp matching a commented line: group 1 = indent, group 2 = code
}

const (
	poundComment  = `^(\s*)#\s?(.*)$`
	slashComment  = `^(\s*)//\s?(.*)$`
	hyphenComment = `^(\s*)--\s?(.*)$`
)

var languages = []Language{
	{"ada", "Ada", "adb", hyphenComment},
	{"c", "C", "c", slashComment},
	{"cpp", "C++", "cpp", slashComment},
	{"clojure", "Clojure", "clj", `^(\s*);;\s?(.*)$`},
	{"crystal", "Crystal", "cr", poundComment},
	{"csharp", "C#", "cs", slashComment},
	{"dart", "Dart", "dart", slashComment},
	{"elixir", "Elixir", "ex", poundComment},
	{"gleam", "Gleam", "gleam", slashComment},
	{"go", "Go", "go", slashComment},
	{"haskell", "Haskell", "hs", hyphenComment},
	{"java", "Java", "java", slashComment},
	{"javascript", "JavaScript", "js", slashComment},
	{"kotlin", "Kotlin", "kt", slashComment},
	{"nim", "Nim", "nim", poundComment},
	{"ocaml", "OCaml", "ml", `^(\s*)\(\*\s?(.*)\*\)$`},
	{"odin", "Odin", "odin", slashComment},
	{"php", "PHP", "php", slashComment},
	{"python", "Python", "py", poundComment},
	{"ruby", "Ruby", "rb", poundComment},
	{"rust", "Rust", "rs", slashComment},
	{"scala", "Scala", "scala", slashComment},
	{"spade", "Spade", "spade", slashComment},
	{"swift", "Swift", "swift", slashComment},
	{"systemverilog", "SystemVerilog", "sv", slashComment},
	{"typescript", "TypeScript", "ts", slashComment},
	{"zig", "Zig", "zig", slashComment},
}

// LookupLanguage returns the language with the given slug. Unknown slugs get a
// best-effort entry so that courses can use languages course-sdk doesn't list.
func LookupLanguage(slug string) Language {
	for _, l := range languages {
		if l.Slug == slug {
			return l
		}
	}
	name := slug
	if name != "" {
		name = strings.ToUpper(name[:1]) + name[1:]
	}
	return Language{Slug: slug, Name: name, Extension: slug, Comment: poundComment}
}

// Buildpack maps a language slug to the buildpack prefix used in dockerfile names.
func Buildpack(lang string) string {
	switch lang {
	case "javascript":
		return "nodejs"
	case "csharp":
		return "dotnet"
	case "typescript":
		return "bun"
	}
	return lang
}

var versionPart = regexp.MustCompile(`\d+`)

// LatestBuildpack returns the newest "<buildpack>-<version>" for the language
// based on the files in dockerfiles/, or "" when there are none. TypeScript
// courses that run on Node.js instead of Bun have a nodejs-<version> file.
func (c *Course) LatestBuildpack(lang string) string {
	latest := c.latestWithPrefix(Buildpack(lang) + "-")
	if latest == "" && lang == "typescript" {
		latest = c.latestWithPrefix("nodejs-")
	}
	return latest
}

func (c *Course) latestWithPrefix(prefix string) string {
	entries, _ := os.ReadDir(filepath.Join(c.Dir, "dockerfiles"))
	var candidates []string
	for _, e := range entries {
		name := strings.TrimSuffix(e.Name(), ".Dockerfile")
		if name != e.Name() && strings.HasPrefix(name, prefix) {
			candidates = append(candidates, name)
		}
	}
	sort.Slice(candidates, func(i, j int) bool {
		return versionLess(strings.TrimPrefix(candidates[i], prefix), strings.TrimPrefix(candidates[j], prefix))
	})
	if len(candidates) == 0 {
		return ""
	}
	return candidates[len(candidates)-1]
}

func versionLess(a, b string) bool {
	pa, pb := versionPart.FindAllString(a, -1), versionPart.FindAllString(b, -1)
	for i := 0; i < len(pa) && i < len(pb); i++ {
		na, _ := strconv.Atoi(pa[i])
		nb, _ := strconv.Atoi(pb[i])
		if na != nb {
			return na < nb
		}
	}
	return len(pa) < len(pb)
}
