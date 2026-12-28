// Package server is the OpenCrafters web app: a course catalog and stage
// instructions UI, a git smart-HTTP server for players' repositories, and the
// test runner that git pushes and `opencrafters test` trigger.
package server

import (
	"context"
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io/fs"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	"opencrafters/internal/course"
	"opencrafters/internal/gitrepo"
	"opencrafters/internal/paths"
	"opencrafters/internal/store"
)

//go:embed web
var webFS embed.FS

// Config configures a Server.
type Config struct {
	Addr       string   // listen address, e.g. 127.0.0.1:4000
	CourseDirs []string // course directories (each containing course-definition.yml)
	Executable string   // path to the opencrafters binary, used by git hooks
}

type Server struct {
	cfg      Config
	home     string
	store    *store.Store
	hub      *hub
	baseURL  string
	repoLock sync.Map // repo id -> *sync.Mutex
}

// Info is written to $OPENCRAFTERS_HOME/server.json so git hooks and the CLI can find the server.
type Info struct {
	URL string `json:"url"`
	PID int    `json:"pid"`
}

func InfoPath() string { return filepath.Join(paths.Home(), "server.json") }

// ReadInfo returns the running server's address, if any.
func ReadInfo() (*Info, error) {
	raw, err := os.ReadFile(InfoPath())
	if err != nil {
		return nil, fmt.Errorf("the OpenCrafters server doesn't seem to be running (start it with `opencrafters serve`)")
	}
	var info Info
	if err := json.Unmarshal(raw, &info); err != nil {
		return nil, err
	}
	return &info, nil
}

func New(cfg Config) (*Server, error) {
	home := paths.Home()
	st, err := store.Open(home)
	if err != nil {
		return nil, err
	}
	if err := os.MkdirAll(reposDir(home), 0o755); err != nil {
		return nil, err
	}
	return &Server{cfg: cfg, home: home, store: st, hub: newHub()}, nil
}

func reposDir(home string) string { return filepath.Join(home, "repos") }

func (s *Server) bareDir(id string) string { return filepath.Join(reposDir(s.home), id+".git") }

// cacheDir keeps a repository's build output between test runs.
func (s *Server) cacheDir(id string) string { return filepath.Join(s.home, "cache", id) }

// courses loads every configured course. Courses are re-read on each call so
// that edits to descriptions and definitions show up without a restart.
func (s *Server) courses() ([]*course.Course, []error) {
	dirs := append([]string(nil), s.cfg.CourseDirs...)
	if entries, err := os.ReadDir(paths.CoursesDir()); err == nil {
		for _, e := range entries {
			// Follow symlinks: `course add <path>` installs local courses as links.
			dir := filepath.Join(paths.CoursesDir(), e.Name())
			if fi, err := os.Stat(dir); err == nil && fi.IsDir() && !strings.HasPrefix(e.Name(), ".") {
				dirs = append(dirs, dir)
			}
		}
	}
	var out []*course.Course
	var errs []error
	seen := map[string]bool{}
	for _, d := range dirs {
		c, err := course.Load(d)
		if err != nil {
			errs = append(errs, err)
			continue
		}
		if seen[c.Slug] {
			continue
		}
		seen[c.Slug] = true
		out = append(out, c)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out, errs
}

func (s *Server) course(slug string) *course.Course {
	cs, _ := s.courses()
	for _, c := range cs {
		if c.Slug == slug {
			return c
		}
	}
	return nil
}

func (s *Server) lockRepo(id string) func() {
	m, _ := s.repoLock.LoadOrStore(id, &sync.Mutex{})
	mu := m.(*sync.Mutex)
	mu.Lock()
	return mu.Unlock
}

// ListenAndServe runs the server until ctx is cancelled.
func (s *Server) ListenAndServe(ctx context.Context, ready func(url string, courses []*course.Course, errs []error)) error {
	ln, err := net.Listen("tcp", s.cfg.Addr)
	if err != nil {
		return err
	}
	port := ln.Addr().(*net.TCPAddr).Port
	host, _, _ := net.SplitHostPort(s.cfg.Addr)
	if host == "" || host == "0.0.0.0" || host == "::" || host == "127.0.0.1" {
		host = "localhost"
	}
	s.baseURL = fmt.Sprintf("http://%s:%d", host, port)

	// Hooks call back into this server; refresh them in case the binary moved.
	for _, r := range s.store.Repos() {
		_ = gitrepo.InstallHook(s.bareDir(r.ID), s.cfg.Executable)
	}
	info, _ := json.Marshal(Info{URL: fmt.Sprintf("http://127.0.0.1:%d", port), PID: os.Getpid()})
	if err := os.WriteFile(InfoPath(), info, 0o644); err != nil {
		return err
	}
	defer os.Remove(InfoPath())

	handler, err := s.routes()
	if err != nil {
		return err
	}
	srv := &http.Server{Handler: handler, ReadHeaderTimeout: 10 * time.Second}
	go func() {
		<-ctx.Done()
		shutdownCtx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = srv.Shutdown(shutdownCtx)
	}()
	if ready != nil {
		cs, errs := s.courses()
		ready(s.baseURL, cs, errs)
	}
	if err := srv.Serve(ln); err != http.ErrServerClosed {
		return err
	}
	return nil
}

// assetETags hashes every embedded web file, keyed by path relative to web/.
func assetETags(static fs.FS) map[string]string {
	tags := map[string]string{}
	_ = fs.WalkDir(static, ".", func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return err
		}
		data, err := fs.ReadFile(static, path)
		if err != nil {
			return err
		}
		sum := sha256.Sum256(data)
		tags[path] = `"` + hex.EncodeToString(sum[:8]) + `"`
		return nil
	})
	return tags
}

func (s *Server) routes() (http.Handler, error) {
	mux := http.NewServeMux()

	gitHandler, err := gitrepo.HTTPHandler(reposDir(s.home), "/git")
	if err != nil {
		return nil, err
	}
	mux.Handle("GET /git/", gitHandler)
	mux.Handle("POST /git/", gitHandler)

	mux.HandleFunc("GET /api/courses", s.handleListCourses)
	mux.HandleFunc("POST /api/courses", s.handleInstallCourse)
	mux.HandleFunc("GET /api/courses/{slug}", s.handleGetCourse)
	mux.HandleFunc("POST /api/courses/{slug}/tester", s.handleFetchTester)
	mux.HandleFunc("GET /api/courses/{slug}/stages/{stage}", s.handleGetStage)
	mux.HandleFunc("GET /api/repos", s.handleListRepos)
	mux.HandleFunc("POST /api/repos", s.handleCreateRepo)
	mux.HandleFunc("GET /api/repos/{id}", s.handleGetRepo)
	mux.HandleFunc("DELETE /api/repos/{id}", s.handleDeleteRepo)
	mux.HandleFunc("GET /api/repos/{id}/events", s.handleEvents)
	mux.HandleFunc("POST /api/repos/{id}/submissions", s.handlePushSubmission)
	mux.HandleFunc("POST /api/repos/{id}/test-runs", s.handleTestRun)
	mux.HandleFunc("GET /api/repos/{id}/stages/{stage}/review-context", s.handleReviewContext)
	mux.HandleFunc("GET /api/repos/{id}/stages/{stage}/review-code", s.handleReviewCode)
	mux.HandleFunc("GET /api/repos/{id}/stages/{stage}/reviews", s.handleListReviews)
	mux.HandleFunc("POST /api/repos/{id}/stages/{stage}/reviews", s.handleCreateReview)
	mux.HandleFunc("GET /api/submissions/{id}/logs", s.handleLogs)

	static, _ := fs.Sub(webFS, "web")
	etags := assetETags(static)
	fileServer := http.FileServer(http.FS(static))
	// Browsers must revalidate the UI on every load (cheap: 304 via ETag), so
	// upgrading the binary never leaves a stale app.js running in the browser.
	mux.Handle("GET /assets/", http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-cache")
		if tag, ok := etags[strings.TrimPrefix(r.URL.Path, "/")]; ok {
			w.Header().Set("ETag", tag)
		}
		fileServer.ServeHTTP(w, r)
	}))
	mux.HandleFunc("GET /", func(w http.ResponseWriter, r *http.Request) {
		// Single-page app: every other path gets index.html.
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("ETag", etags["index.html"])
		http.ServeFileFS(w, r, static, "index.html")
	})
	return mux, nil
}
