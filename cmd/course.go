package main

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"github.com/spf13/cobra"

	"opencrafters/internal/course"
	"opencrafters/internal/paths"
	"opencrafters/internal/tester"
)

var courseCmd = &cobra.Command{
	Use:   "course",
	Short: "Develop, test and install courses (course-sdk format)",
}

// loadCourseHere loads the course containing the current directory.
func loadCourseHere() (*course.Course, error) {
	dir, err := course.FindUp(".")
	if err != nil {
		return nil, err
	}
	return course.Load(dir)
}

func languageFilter(c *course.Course, arg string) ([]string, error) {
	if arg == "" || arg == "all" {
		return c.LanguageSlugs(), nil
	}
	var out []string
	for _, l := range strings.Split(arg, ",") {
		l = strings.TrimSpace(l)
		if !c.HasStarter(l) {
			return nil, fmt.Errorf("%s has no starter templates for %q", c.Name, l)
		}
		out = append(out, l)
	}
	return out, nil
}

var courseCompileCmd = &cobra.Command{
	Use:   "compile [language[,language...]]",
	Short: "Compile starter templates into compiled_starters/ and first-stage solutions",
	Args:  cobra.MaximumNArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		c, err := loadCourseHere()
		if err != nil {
			return err
		}
		langs, err := languageFilter(c, strings.Join(args, ""))
		if err != nil {
			return err
		}
		return compileLanguages(c, langs)
	},
}

func compileLanguages(c *course.Course, langs []string) error {
	for _, lang := range langs {
		if _, err := os.Stat(c.StarterTemplateDir(lang)); err != nil {
			fmt.Printf("- %s: no starter_templates, using compiled_starters as-is\n", lang)
			continue
		}
		fmt.Printf("- compiling starter template for %s-%s\n", c.Slug, lang)
		if err := c.CompileStarter(lang, c.CompiledStarterDir(lang)); err != nil {
			return fmt.Errorf("%s: %w", lang, err)
		}
		fmt.Printf("- compiling first stage solution for %s-%s\n", c.Slug, lang)
		if _, err := c.CompileFirstStageSolution(lang); err != nil {
			return fmt.Errorf("%s: %w", lang, err)
		}
	}
	return nil
}

var courseTestNoCompile bool

var courseTestCmd = &cobra.Command{
	Use:   "test <language|all> [stage[,stage...]]",
	Short: "Run the tester against the solutions in solutions/<language>",
	Long: `Run the tester against every solution in solutions/<language>/NN-<stage>/code,
testing each one against its own stage, like "course-sdk test".`,
	Args: cobra.RangeArgs(1, 2),
	RunE: func(cmd *cobra.Command, args []string) error {
		c, err := loadCourseHere()
		if err != nil {
			return err
		}
		langs, err := languageFilter(c, args[0])
		if err != nil {
			return err
		}
		var onlyStages map[string]bool
		if len(args) == 2 {
			onlyStages = map[string]bool{}
			for _, s := range strings.Split(args[1], ",") {
				onlyStages[strings.TrimSpace(s)] = true
			}
		}
		if !courseTestNoCompile {
			fmt.Println("Compiling... (use --no-compile to skip)")
			if err := compileLanguages(c, langs); err != nil {
				return err
			}
		}
		testerDir, err := tester.Resolve(c)
		if err != nil {
			return err
		}

		failed := 0
		for _, lang := range langs {
			entries, err := os.ReadDir(c.SolutionsDir(lang))
			if err != nil {
				fmt.Printf("\n\x1b[33m%s: no solutions found in %s\x1b[0m\n", lang, c.SolutionsDir(lang))
				continue
			}
			for _, e := range entries {
				stage := stageForSolutionDir(c, e.Name())
				if stage == nil {
					if e.IsDir() {
						return fmt.Errorf("solution directory %q does not match any stage (expected NN-<slug>)", e.Name())
					}
					continue
				}
				if onlyStages != nil && !onlyStages[stage.Slug] {
					continue
				}
				fmt.Printf("\n\x1b[1m▸ Testing %s solution for %s\x1b[0m\n", lang, stage.Title())
				ok, err := testSolution(testerDir, filepath.Join(c.SolutionsDir(lang), e.Name(), "code"), stage)
				if err != nil {
					return err
				}
				if !ok {
					failed++
					fmt.Printf("\x1b[31m✗ %s failed\x1b[0m\n", e.Name())
				} else {
					fmt.Printf("\x1b[32m✓ %s passed\x1b[0m\n", e.Name())
				}
			}
		}
		if failed > 0 {
			return fmt.Errorf("%d solution(s) failed", failed)
		}
		fmt.Println("\nAll solutions passed.")
		return nil
	},
}

func stageForSolutionDir(c *course.Course, name string) *course.Stage {
	for _, s := range c.Stages {
		if s.SolutionDir() == name {
			return s
		}
	}
	return nil
}

func testSolution(testerDir, codeDir string, stage *course.Stage) (bool, error) {
	tmp, err := os.MkdirTemp("", "opencrafters-solution-")
	if err != nil {
		return false, err
	}
	defer os.RemoveAll(tmp)
	if err := course.CopyDir(codeDir, tmp); err != nil {
		return false, err
	}
	start := time.Now()
	ok, err := tester.Run(context.Background(), testerDir, tmp, []*course.Stage{stage}, os.Stdout)
	fmt.Printf("\x1b[2m(took %s)\x1b[0m\n", time.Since(start).Round(time.Millisecond))
	return ok, err
}

var courseCheckCmd = &cobra.Command{
	Use:   "check",
	Short: "Check the course for missing descriptions, starters and tester",
	RunE: func(cmd *cobra.Command, args []string) error {
		c, err := loadCourseHere()
		if err != nil {
			return err
		}
		problems := 0
		report := func(format string, a ...any) {
			problems++
			fmt.Printf("  \x1b[31m✗\x1b[0m "+format+"\n", a...)
		}
		fmt.Printf("%s (%s): %d stages, %d extensions\n", c.Name, c.Slug, len(c.Stages), len(c.Extensions))
		for _, st := range c.Stages {
			if _, err := c.DescriptionPath(st); err != nil {
				report("stage %s has no stage_descriptions/*-%s.md", st.Slug, st.Slug)
			}
			if st.Difficulty == "" {
				report("stage %s has no difficulty", st.Slug)
			}
			if st.PrimaryExtensionSlug != "" && c.Extension(st.PrimaryExtensionSlug) == nil {
				report("stage %s references unknown extension %q", st.Slug, st.PrimaryExtensionSlug)
			}
		}
		for _, l := range c.Languages {
			if !c.HasStarter(l.Slug) {
				report("language %s is listed but has no starter_templates/%s or compiled_starters/%s", l.Slug, l.Slug, l.Slug)
			}
		}
		if _, err := tester.Resolve(c); err != nil {
			report("no tester: add tester/test.sh or run `opencrafters course fetch-tester`")
		}
		if problems > 0 {
			return fmt.Errorf("%d problem(s) found", problems)
		}
		fmt.Println("  \x1b[32m✓\x1b[0m everything looks good")
		return nil
	},
}

var fetchTesterRepo string

var courseFetchTesterCmd = &cobra.Command{
	Use:   "fetch-tester [course-dir]",
	Short: "Download (or build) the course's tester from GitHub",
	Long: `Fetch the tester for a course into $OPENCRAFTERS_HOME/testers/<slug>.

By default the tester comes from github.com/codecrafters-io/<slug>-tester:
the latest release binary is downloaded, or the source is built with Go if
no release is available. Use --repo to fetch from another repository.`,
	Args: cobra.MaximumNArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		dir := "."
		if len(args) == 1 {
			dir = args[0]
		}
		root, err := course.FindUp(dir)
		if err != nil {
			return err
		}
		c, err := course.Load(root)
		if err != nil {
			return err
		}
		dest, err := tester.Fetch(c.Slug, fetchTesterRepo, os.Stdout)
		if err != nil {
			return err
		}
		fmt.Printf("Tester installed in %s\n", dest)
		return nil
	},
}

var courseAddCmd = &cobra.Command{
	Use:   "add <git-url|path>",
	Short: "Install a course into $OPENCRAFTERS_HOME/courses",
	Long: `Install a course so "opencrafters serve" always loads it.

Accepts a git URL (cloned) or a local path (symlinked). If the course has no
tester/ directory, its tester is fetched as with "course fetch-tester".

Example:
  opencrafters course add https://github.com/codecrafters-io/build-your-own-grep`,
	Args: cobra.ExactArgs(1),
	RunE: func(cmd *cobra.Command, args []string) error {
		src := args[0]
		if err := os.MkdirAll(paths.CoursesDir(), 0o755); err != nil {
			return err
		}
		tmp, err := os.MkdirTemp(paths.CoursesDir(), ".adding-")
		if err != nil {
			return err
		}
		defer os.RemoveAll(tmp)

		var dir string
		if fi, err := os.Stat(src); err == nil && fi.IsDir() {
			abs, _ := filepath.Abs(src)
			c, err := course.Load(abs)
			if err != nil {
				return err
			}
			dir = filepath.Join(paths.CoursesDir(), c.Slug)
			_ = os.Remove(dir)
			if err := os.Symlink(abs, dir); err != nil {
				return err
			}
		} else {
			clone := filepath.Join(tmp, "course")
			git := exec.Command("git", "clone", "--depth", "1", src, clone)
			git.Stdout, git.Stderr = os.Stdout, os.Stderr
			if err := git.Run(); err != nil {
				return fmt.Errorf("cloning %s: %w", src, err)
			}
			c, err := course.Load(clone)
			if err != nil {
				return err
			}
			dir = filepath.Join(paths.CoursesDir(), c.Slug)
			if _, err := os.Stat(dir); err == nil {
				return fmt.Errorf("a course named %q is already installed at %s", c.Slug, dir)
			}
			if err := os.Rename(clone, dir); err != nil {
				return err
			}
		}

		c, err := course.Load(dir)
		if err != nil {
			return err
		}
		fmt.Printf("Installed %s in %s\n", c.Name, dir)
		if _, err := tester.Resolve(c); err != nil {
			fmt.Println("Fetching tester...")
			if _, err := tester.Fetch(c.Slug, "", os.Stdout); err != nil {
				fmt.Printf("\x1b[33mCould not fetch a tester: %v\x1b[0m\nRun `opencrafters course fetch-tester --repo owner/name %s` to try another repository.\n", err, dir)
			}
		}
		return nil
	},
}

func init() {
	courseTestCmd.Flags().BoolVar(&courseTestNoCompile, "no-compile", false, "skip compiling starter code & solutions before testing")
	courseFetchTesterCmd.Flags().StringVar(&fetchTesterRepo, "repo", "", "GitHub repository (owner/name) to fetch the tester from")
	courseCmd.AddCommand(courseCompileCmd, courseTestCmd, courseCheckCmd, courseFetchTesterCmd, courseAddCmd)
}
