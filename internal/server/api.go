package server

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"

	"opencrafters/internal/course"
	"opencrafters/internal/gitrepo"
	"opencrafters/internal/install"
	"opencrafters/internal/store"
	"opencrafters/internal/tester"
)

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, format string, args ...any) {
	writeJSON(w, status, map[string]string{"error": fmt.Sprintf(format, args...)})
}

// ---- view models ----

type languageView struct {
	Slug string `json:"slug"`
	Name string `json:"name"`
}

type stageView struct {
	Slug          string `json:"slug"`
	Name          string `json:"name"`
	Number        int    `json:"number"`
	Difficulty    string `json:"difficulty"`
	MarketingHTML string `json:"marketing_html"`
	Extension     string `json:"extension,omitempty"`
}

type extensionView struct {
	Slug            string `json:"slug"`
	Name            string `json:"name"`
	DescriptionHTML string `json:"description_html"`
}

type courseView struct {
	Slug                 string          `json:"slug"`
	Name                 string          `json:"name"`
	ShortName            string          `json:"short_name"`
	ReleaseStatus        string          `json:"release_status"`
	Difficulty           string          `json:"difficulty"`
	DescriptionHTML      string          `json:"description_html"`
	ShortDescriptionHTML string          `json:"short_description_html"`
	CompletionPercentage int             `json:"completion_percentage"`
	Languages            []languageView  `json:"languages"`
	Stages               []stageView     `json:"stages"`
	Extensions           []extensionView `json:"extensions"`
	TesterReady          bool            `json:"tester_ready"`
	TesterError          string          `json:"tester_error,omitempty"`
	Runner               string          `json:"runner"`                 // "native" or "docker"
	DockerError          string          `json:"docker_error,omitempty"` // set when the runner is docker and Docker isn't usable

	// On Linux: what to install to run these languages without Docker.
	InstallForNative []installHint `json:"install_for_native,omitempty"`
}

type installHint struct {
	Language languageView `json:"language"`
	Missing  []string     `json:"missing"`
}

func langView(slug string) languageView {
	l := course.LookupLanguage(slug)
	return languageView{Slug: l.Slug, Name: l.Name}
}

func newCourseView(c *course.Course) courseView {
	v := courseView{
		Slug:                 c.Slug,
		Name:                 c.Name,
		ShortName:            c.ShortName,
		ReleaseStatus:        c.ReleaseStatus,
		Difficulty:           c.Marketing.Difficulty,
		DescriptionHTML:      course.MarkdownToHTML(c.DescriptionMD),
		ShortDescriptionHTML: course.MarkdownToHTML(c.ShortDescriptionMD),
		CompletionPercentage: c.CompletionPercentage,
		Languages:            []languageView{},
		Stages:               []stageView{},
		Extensions:           []extensionView{},
	}
	if v.ShortName == "" {
		v.ShortName = c.Name
	}
	for _, slug := range c.LanguageSlugs() {
		v.Languages = append(v.Languages, langView(slug))
	}
	for _, st := range c.Stages {
		v.Stages = append(v.Stages, stageView{
			Slug: st.Slug, Name: st.Name, Number: st.Number, Difficulty: st.Difficulty,
			MarketingHTML: course.MarkdownToHTML(st.MarketingMD), Extension: st.PrimaryExtensionSlug,
		})
	}
	for _, e := range c.Extensions {
		v.Extensions = append(v.Extensions, extensionView{Slug: e.Slug, Name: e.Name, DescriptionHTML: course.MarkdownToHTML(e.DescriptionMarkdown)})
	}
	if _, err := tester.Resolve(c); err != nil {
		v.TesterError = err.Error()
	} else {
		v.TesterReady = true
	}
	v.Runner = course.RunnerNative
	for _, slug := range c.LanguageSlugs() {
		runner, missing := c.Runner(slug)
		if runner != course.RunnerDocker {
			continue
		}
		v.Runner = runner
		if len(missing) > 0 {
			v.InstallForNative = append(v.InstallForNative, installHint{langView(slug), missing})
		}
	}
	if v.Runner == course.RunnerDocker {
		if err := dockerStatus(); err != nil {
			v.DockerError = err.Error()
		}
	}
	return v
}

type repoView struct {
	ID              string               `json:"id"`
	Course          courseSummary        `json:"course"`
	Language        languageView         `json:"language"`
	CreatedAt       time.Time            `json:"created_at"`
	CurrentStage    string               `json:"current_stage"`
	CompletedStages map[string]time.Time `json:"completed_stages"`
	SetupComplete   bool                 `json:"setup_complete"`
	LastPushAt      *time.Time           `json:"last_push_at,omitempty"`
	CloneURL        string               `json:"clone_url"`
	CloneDir        string               `json:"clone_dir"`
	Submissions     []*store.Submission  `json:"submissions"`
	Reviews         map[string]int       `json:"reviews"` // stage -> number of comments in its latest AI review
}

type courseSummary struct {
	Slug       string `json:"slug"`
	Name       string `json:"name"`
	StageCount int    `json:"stage_count"`
	Missing    bool   `json:"missing,omitempty"` // the course directory is no longer loaded
}

func (s *Server) newRepoView(r *http.Request, repo *store.Repo) repoView {
	cs := courseSummary{Slug: repo.CourseSlug, Name: repo.CourseSlug, Missing: true}
	if c := s.course(repo.CourseSlug); c != nil {
		cs = courseSummary{Slug: c.Slug, Name: c.Name, StageCount: len(c.Stages)}
	}
	subs := s.store.Submissions(repo.ID, 25)
	if subs == nil {
		subs = []*store.Submission{}
	}
	reviews := map[string]int{}
	for _, rev := range s.store.Reviews(repo.ID) { // newest first
		if _, seen := reviews[rev.Stage]; !seen {
			reviews[rev.Stage] = len(rev.Comments)
		}
	}
	return repoView{
		ID:              repo.ID,
		Course:          cs,
		Language:        langView(repo.Language),
		CreatedAt:       repo.CreatedAt,
		CurrentStage:    repo.CurrentStage,
		CompletedStages: repo.CompletedStages,
		SetupComplete:   repo.SetupComplete,
		LastPushAt:      repo.LastPushAt,
		CloneURL:        s.publicURL(r) + "/git/" + repo.ID + ".git",
		CloneDir:        "opencrafters-" + repo.CourseSlug + "-" + repo.Language,
		Submissions:     subs,
		Reviews:         reviews,
	}
}

// publicURL is the base URL as seen by the browser (so clone URLs match the host used).
func (s *Server) publicURL(r *http.Request) string {
	if r != nil && r.Host != "" {
		return "http://" + r.Host
	}
	return s.baseURL
}

// ---- courses ----

func (s *Server) handleListCourses(w http.ResponseWriter, r *http.Request) {
	cs, errs := s.courses()
	out := struct {
		Courses []courseView `json:"courses"`
		Errors  []string     `json:"errors"`
	}{Courses: []courseView{}, Errors: []string{}}
	for _, c := range cs {
		out.Courses = append(out.Courses, newCourseView(c))
	}
	for _, e := range errs {
		out.Errors = append(out.Errors, e.Error())
	}
	writeJSON(w, http.StatusOK, out)
}

func (s *Server) handleGetCourse(w http.ResponseWriter, r *http.Request) {
	c := s.course(r.PathValue("slug"))
	if c == nil {
		writeError(w, http.StatusNotFound, "course %q not found", r.PathValue("slug"))
		return
	}
	writeJSON(w, http.StatusOK, newCourseView(c))
}

func (s *Server) handleGetStage(w http.ResponseWriter, r *http.Request) {
	c := s.course(r.PathValue("slug"))
	if c == nil {
		writeError(w, http.StatusNotFound, "course %q not found", r.PathValue("slug"))
		return
	}
	st := c.Stage(r.PathValue("stage"))
	if st == nil {
		writeError(w, http.StatusNotFound, "stage %q not found", r.PathValue("stage"))
		return
	}
	markdown, err := c.DescriptionMarkdown(st, r.URL.Query().Get("language"))
	if err != nil {
		markdown = "_This stage has no description yet._\n\n" + st.MarketingMD
	}
	writeJSON(w, http.StatusOK, map[string]any{
		"slug":             st.Slug,
		"name":             st.Name,
		"number":           st.Number,
		"difficulty":       st.Difficulty,
		"extension":        st.PrimaryExtensionSlug,
		"description_html": course.MarkdownToHTML(markdown),
	})
}

// ---- repos ----

func (s *Server) handleListRepos(w http.ResponseWriter, r *http.Request) {
	out := []repoView{}
	for _, repo := range s.store.Repos() {
		if course := r.URL.Query().Get("course"); course != "" && repo.CourseSlug != course {
			continue
		}
		out = append(out, s.newRepoView(r, repo))
	}
	writeJSON(w, http.StatusOK, out)
}

func (s *Server) handleGetRepo(w http.ResponseWriter, r *http.Request) {
	repo, ok := s.store.Repo(r.PathValue("id"))
	if !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return
	}
	writeJSON(w, http.StatusOK, s.newRepoView(r, repo))
}

func (s *Server) handleCreateRepo(w http.ResponseWriter, r *http.Request) {
	var req struct {
		Course   string `json:"course"`
		Language string `json:"language"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "invalid request: %v", err)
		return
	}
	c := s.course(req.Course)
	if c == nil {
		writeError(w, http.StatusNotFound, "course %q not found", req.Course)
		return
	}
	if !c.HasStarter(req.Language) {
		writeError(w, http.StatusBadRequest, "%s has no starter code for %q", c.Name, req.Language)
		return
	}

	starter := c.CompiledStarterDir(req.Language)
	if _, err := os.Stat(starter); err != nil {
		tmp, err := os.MkdirTemp("", "opencrafters-compile-")
		if err != nil {
			writeError(w, http.StatusInternalServerError, "%v", err)
			return
		}
		defer os.RemoveAll(tmp)
		starter = tmp + "/starter"
		if err := c.CompileStarter(req.Language, starter); err != nil {
			writeError(w, http.StatusInternalServerError, "compiling starter code: %v", err)
			return
		}
	}

	repo := &store.Repo{
		ID:           fmt.Sprintf("%s-%s-%s", c.Slug, req.Language, store.NewID(3)),
		CourseSlug:   c.Slug,
		Language:     req.Language,
		CreatedAt:    time.Now(),
		CurrentStage: c.Stages[0].Slug,
	}
	if err := gitrepo.Create(s.bareDir(repo.ID), starter, map[string]string{ReviewCommandPath: ReviewCommand}, s.cfg.Executable); err != nil {
		writeError(w, http.StatusInternalServerError, "creating repository: %v", err)
		return
	}
	if err := s.store.CreateRepo(repo); err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	writeJSON(w, http.StatusCreated, s.newRepoView(r, repo))
}

func (s *Server) handleDeleteRepo(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.store.Repo(id); !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return
	}
	unlock := s.lockRepo(id)
	defer unlock()
	if err := os.RemoveAll(s.bareDir(id)); err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	_ = os.RemoveAll(s.cacheDir(id)) // only build output: not worth failing for
	if err := s.store.DeleteRepo(id); err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

// ---- live updates ----

func (s *Server) handleEvents(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.store.Repo(id); !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return
	}
	flusher, ok := w.(http.Flusher)
	if !ok {
		writeError(w, http.StatusInternalServerError, "streaming unsupported")
		return
	}
	ch, unsubscribe := s.hub.subscribe(id)
	defer unsubscribe()

	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("X-Accel-Buffering", "no")
	fmt.Fprint(w, "retry: 2000\n: connected\n\n")
	flusher.Flush()

	heartbeat := time.NewTicker(20 * time.Second)
	defer heartbeat.Stop()
	for {
		select {
		case <-r.Context().Done():
			return
		case payload := <-ch:
			fmt.Fprintf(w, "data: %s\n\n", payload)
			flusher.Flush()
		case <-heartbeat.C:
			fmt.Fprint(w, ": ping\n\n")
			flusher.Flush()
		}
	}
}

func (s *Server) handleLogs(w http.ResponseWriter, r *http.Request) {
	sub, ok := s.store.Submission(r.PathValue("id"))
	if !ok {
		writeError(w, http.StatusNotFound, "submission not found")
		return
	}
	f, err := os.Open(s.store.LogPath(sub.ID))
	if err != nil {
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		return
	}
	defer f.Close()
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	_, _ = io.Copy(w, f)
}

// ---- installing courses ----

// installMu serializes installs: they clone into a shared directory.
var installMu sync.Mutex

func (s *Server) handleInstallCourse(w http.ResponseWriter, r *http.Request) {
	var req struct {
		Source string `json:"source"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil || strings.TrimSpace(req.Source) == "" {
		writeError(w, http.StatusBadRequest, "expected {\"source\": \"<git url or owner/repo>\"}")
		return
	}
	if !install.IsRemote(req.Source) {
		writeError(w, http.StatusBadRequest, "%q is not a git URL or GitHub owner/repo", req.Source)
		return
	}
	installMu.Lock()
	defer installMu.Unlock()
	var log bytes.Buffer
	c, err := install.Course(req.Source, &log)
	if err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error(), "log": log.String()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"course": newCourseView(c), "log": log.String()})
}

func (s *Server) handleFetchTester(w http.ResponseWriter, r *http.Request) {
	c := s.course(r.PathValue("slug"))
	if c == nil {
		writeError(w, http.StatusNotFound, "course %q not found", r.PathValue("slug"))
		return
	}
	installMu.Lock()
	defer installMu.Unlock()
	var log bytes.Buffer
	if _, err := tester.Fetch(c.Slug, "", &log); err != nil {
		writeJSON(w, http.StatusBadGateway, map[string]string{"error": err.Error(), "log": log.String()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"course": newCourseView(c), "log": log.String()})
}

// dockerStatus checks whether Docker is reachable, caching the answer briefly
// so course pages stay fast.
var dockerCache struct {
	sync.Mutex
	checked time.Time
	err     error
}

func dockerStatus() error {
	dockerCache.Lock()
	defer dockerCache.Unlock()
	if time.Since(dockerCache.checked) > 20*time.Second {
		dockerCache.err = tester.DockerAvailable(context.Background())
		dockerCache.checked = time.Now()
	}
	return dockerCache.err
}
