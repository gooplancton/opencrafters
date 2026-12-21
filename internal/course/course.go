// Package course loads challenges written in the CodeCrafters course-sdk
// format (https://github.com/codecrafters-io/course-sdk).
//
// A course is a directory containing:
//
//	course-definition.yml            metadata, languages, extensions and stages
//	stage_descriptions/<ext>-NN-<slug>.md  stage instructions (mustache + markdown)
//	starter_templates/all/code/      files shared by every language
//	starter_templates/<lang>/code/   per-language starter code
//	starter_templates/<lang>/config.yml   template attributes
//	compiled_starters/<lang>/        generated starter repositories
//	solutions/<lang>/NN-<slug>/code/ reference solutions
//	dockerfiles/<buildpack>-<ver>.Dockerfile
//
// OpenCrafters additionally looks for a tester in tester/ (see package tester).
package course

import (
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

const DefinitionFile = "course-definition.yml"

// Course is a parsed course-definition.yml plus the directory it lives in.
type Course struct {
	Dir string `yaml:"-"`

	Slug                 string           `yaml:"slug" json:"slug"`
	Name                 string           `yaml:"name" json:"name"`
	ShortName            string           `yaml:"short_name" json:"short_name"`
	ReleaseStatus        string           `yaml:"release_status" json:"release_status"`
	DescriptionMD        string           `yaml:"description_md" json:"description_md"`
	ShortDescriptionMD   string           `yaml:"short_description_md" json:"short_description_md"`
	CompletionPercentage int              `yaml:"completion_percentage" json:"completion_percentage"`
	ConceptSlugs         []string         `yaml:"concept_slugs" json:"concept_slugs,omitempty"`
	Languages            []CourseLanguage `yaml:"languages" json:"-"`
	Marketing            Marketing        `yaml:"marketing" json:"marketing"`
	Extensions           []Extension      `yaml:"extensions" json:"extensions"`
	Stages               []*Stage         `yaml:"stages" json:"stages"`

	// Config is the optional opencrafters.yml next to course-definition.yml.
	Config Config `yaml:"-" json:"-"`
}

type CourseLanguage struct {
	Slug                 string   `yaml:"slug"`
	ReleaseStatus        string   `yaml:"release_status"`
	AlphaTesterUsernames []string `yaml:"alpha_tester_usernames"`
}

type Marketing struct {
	Difficulty                     string `yaml:"difficulty" json:"difficulty"`
	SampleExtensionIdeaTitle       string `yaml:"sample_extension_idea_title" json:"sample_extension_idea_title,omitempty"`
	SampleExtensionIdeaDescription string `yaml:"sample_extension_idea_description" json:"sample_extension_idea_description,omitempty"`
}

type Extension struct {
	Slug                string `yaml:"slug" json:"slug"`
	Name                string `yaml:"name" json:"name"`
	DescriptionMarkdown string `yaml:"description_markdown" json:"description_markdown"`
}

// Stage is one entry of the stages list. Number is 1-based and assigned in
// definition order, matching course-sdk's solution directory numbering.
type Stage struct {
	Slug                    string   `yaml:"slug" json:"slug"`
	Name                    string   `yaml:"name" json:"name"`
	Difficulty              string   `yaml:"difficulty" json:"difficulty"`
	MarketingMD             string   `yaml:"marketing_md" json:"marketing_md"`
	ConceptSlugs            []string `yaml:"concept_slugs" json:"concept_slugs,omitempty"`
	PrimaryExtensionSlug    string   `yaml:"primary_extension_slug" json:"primary_extension_slug,omitempty"`
	SecondaryExtensionSlugs []string `yaml:"secondary_extension_slugs" json:"-"`
	TesterSourceCodeURL     string   `yaml:"tester_source_code_url" json:"tester_source_code_url,omitempty"`

	Number int `yaml:"-" json:"number"`
}

// SolutionDir is the directory name course-sdk uses for this stage's solution, e.g. "01-cq2".
func (s *Stage) SolutionDir() string {
	return fmt.Sprintf("%02d-%s", s.Number, s.Slug)
}

// LogPrefix is the prefix testers print before every log line, e.g. "tester::#CQ2".
func (s *Stage) LogPrefix() string {
	return "tester::#" + strings.ToUpper(s.Slug)
}

// Title is the human-readable test case title, e.g. "Stage #1: Match a literal character".
func (s *Stage) Title() string {
	return fmt.Sprintf("Stage #%d (%s): %s", s.Number, s.Slug, s.Name)
}

// Load parses dir/course-definition.yml.
func Load(dir string) (*Course, error) {
	abs, err := filepath.Abs(dir)
	if err != nil {
		return nil, err
	}
	data, err := os.ReadFile(filepath.Join(abs, DefinitionFile))
	if err != nil {
		return nil, fmt.Errorf("%s is not a course directory: %w", abs, err)
	}
	var c Course
	if err := yaml.Unmarshal(data, &c); err != nil {
		return nil, fmt.Errorf("invalid %s: %w", DefinitionFile, err)
	}
	c.Dir = abs
	if err := c.validate(); err != nil {
		return nil, fmt.Errorf("invalid %s in %s: %w", DefinitionFile, abs, err)
	}
	for i, s := range c.Stages {
		s.Number = i + 1
	}
	if c.Config, err = loadConfig(abs); err != nil {
		return nil, err
	}
	return &c, nil
}

// FindUp walks up from dir until it finds a course-definition.yml.
func FindUp(dir string) (string, error) {
	dir, err := filepath.Abs(dir)
	if err != nil {
		return "", err
	}
	for {
		if _, err := os.Stat(filepath.Join(dir, DefinitionFile)); err == nil {
			return dir, nil
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			return "", fmt.Errorf("%s not found in this directory or any parent", DefinitionFile)
		}
		dir = parent
	}
}

func (c *Course) validate() error {
	if c.Slug == "" {
		return fmt.Errorf("slug is required")
	}
	if c.Name == "" {
		return fmt.Errorf("name is required")
	}
	if len(c.Stages) == 0 {
		return fmt.Errorf("at least one stage is required")
	}
	seen := map[string]bool{}
	for i, s := range c.Stages {
		if s.Slug == "" || s.Name == "" {
			return fmt.Errorf("stage %d needs both a slug and a name", i+1)
		}
		if seen[s.Slug] {
			return fmt.Errorf("duplicate stage slug %q", s.Slug)
		}
		seen[s.Slug] = true
	}
	return nil
}

// Stage returns the stage with the given slug, or nil.
func (c *Course) Stage(slug string) *Stage {
	for _, s := range c.Stages {
		if s.Slug == slug {
			return s
		}
	}
	return nil
}

// StagesThrough returns every stage from the first up to and including slug.
func (c *Course) StagesThrough(slug string) []*Stage {
	for i, s := range c.Stages {
		if s.Slug == slug {
			return c.Stages[:i+1]
		}
	}
	return nil
}

// NextStage returns the stage after slug, or nil if slug is the last stage.
func (c *Course) NextStage(slug string) *Stage {
	for i, s := range c.Stages {
		if s.Slug == slug && i+1 < len(c.Stages) {
			return c.Stages[i+1]
		}
	}
	return nil
}

// Extension returns the extension with the given slug, or nil.
func (c *Course) Extension(slug string) *Extension {
	for i := range c.Extensions {
		if c.Extensions[i].Slug == slug {
			return &c.Extensions[i]
		}
	}
	return nil
}

// LanguageSlugs lists the languages a player can actually pick: those declared
// in course-definition.yml that have starter code (compiled or as templates).
// Languages declared without starter code are skipped. If the definition lists
// no languages, every language with starter code is offered.
func (c *Course) LanguageSlugs() []string {
	var declared []string
	for _, l := range c.Languages {
		declared = append(declared, l.Slug)
	}
	if len(declared) == 0 {
		declared = c.templateLanguageSlugs()
	}
	var out []string
	for _, slug := range declared {
		if c.HasStarter(slug) {
			out = append(out, slug)
		}
	}
	return out
}

func (c *Course) templateLanguageSlugs() []string {
	seen := map[string]bool{}
	for _, root := range []string{"starter_templates", "compiled_starters"} {
		entries, _ := os.ReadDir(filepath.Join(c.Dir, root))
		for _, e := range entries {
			if e.IsDir() && e.Name() != "all" {
				seen[e.Name()] = true
			}
		}
	}
	var out []string
	for s := range seen {
		out = append(out, s)
	}
	sort.Strings(out)
	return out
}

// HasStarter reports whether starter code exists for the language.
func (c *Course) HasStarter(lang string) bool {
	return isDir(c.CompiledStarterDir(lang)) || isDir(c.StarterTemplateDir(lang))
}

func (c *Course) CompiledStarterDir(lang string) string {
	return filepath.Join(c.Dir, "compiled_starters", lang)
}

func (c *Course) StarterTemplateDir(lang string) string {
	return filepath.Join(c.Dir, "starter_templates", lang, "code")
}

func (c *Course) SolutionsDir(lang string) string {
	return filepath.Join(c.Dir, "solutions", lang)
}

// TesterDir is where a course may ship its own tester (test.sh + friends).
func (c *Course) TesterDir() string {
	return filepath.Join(c.Dir, "tester")
}

func isDir(p string) bool {
	fi, err := os.Stat(p)
	return err == nil && fi.IsDir()
}
