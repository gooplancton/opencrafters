package server

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"strings"
	"time"

	"opencrafters/internal/archive"
	"opencrafters/internal/course"
	"opencrafters/internal/gitrepo"
	"opencrafters/internal/store"
	"opencrafters/internal/tester"
)

const (
	ansiReset  = "\x1b[0m"
	ansiGreen  = "\x1b[32m"
	ansiRed    = "\x1b[31m"
	ansiYellow = "\x1b[33m"
	ansiBold   = "\x1b[1m"
	ansiDim    = "\x1b[2m"

	// StatusTrailer carries the outcome of a streamed run: passed, failed or error.
	StatusTrailer = "X-Opencrafters-Status"
)

type runRequest struct {
	repoID   string
	kind     store.SubmissionKind
	commit   string
	previous bool                   // also run earlier stages (always true for pushes)
	prepare  func(dir string) error // writes the code under test into dir
}

// streamWriter writes to an HTTP response, flushing after each write, and
// keeps going silently if the client goes away so the run still completes.
type streamWriter struct {
	w      http.ResponseWriter
	broken bool
}

func (s *streamWriter) Write(b []byte) (int, error) {
	if !s.broken {
		if _, err := s.w.Write(b); err != nil {
			s.broken = true
		} else if f, ok := s.w.(http.Flusher); ok {
			f.Flush()
		}
	}
	return len(b), nil
}

// run executes one submission, streaming its log to stream (may be nil).
func (s *Server) run(ctx context.Context, req runRequest, stream io.Writer) (store.SubmissionStatus, error) {
	unlock := s.lockRepo(req.repoID)
	defer unlock()

	repo, ok := s.store.Repo(req.repoID)
	if !ok {
		return store.StatusError, fmt.Errorf("repository %s not found", req.repoID)
	}
	c := s.course(repo.CourseSlug)
	if c == nil {
		return store.StatusError, fmt.Errorf("course %q is not loaded by this server", repo.CourseSlug)
	}
	current := c.Stage(repo.CurrentStage)
	if current == nil {
		current = c.Stages[0]
	}
	stages := []*course.Stage{current}
	if req.previous {
		for _, st := range c.StagesThrough(current.Slug) {
			if st != current {
				stages = append(stages, st)
			}
		}
	}

	sub := &store.Submission{
		ID:        store.NewID(8),
		RepoID:    repo.ID,
		Kind:      req.kind,
		Commit:    req.commit,
		Stage:     current.Slug,
		Status:    store.StatusRunning,
		CreatedAt: time.Now(),
	}
	for _, st := range stages {
		sub.Stages = append(sub.Stages, st.Slug)
	}
	if req.kind == store.KindPush {
		sub.CommitMsg = gitrepo.CommitMessage(s.bareDir(repo.ID), req.commit)
		now := time.Now()
		repo, _ = s.store.UpdateRepo(repo.ID, func(r *store.Repo) {
			r.SetupComplete = true
			r.LastPushAt = &now
		})
		s.hub.publish(Event{Type: "repo", RepoID: repo.ID, Repo: s.newRepoView(nil, repo)})
	}
	if err := s.store.CreateSubmission(sub); err != nil {
		return store.StatusError, err
	}
	s.hub.publish(Event{Type: "submission", RepoID: repo.ID, Submission: sub})

	logFile, err := os.Create(s.store.LogPath(sub.ID))
	if err != nil {
		return store.StatusError, err
	}
	defer logFile.Close()
	writers := []io.Writer{logFile, &logWriter{hub: s.hub, repoID: repo.ID, subID: sub.ID}}
	if stream != nil {
		writers = append(writers, stream)
	}
	out := io.MultiWriter(writers...)

	status := s.execute(ctx, c, repo, current, stages, req, out)

	finished := time.Now()
	sub, _ = s.store.UpdateSubmission(sub.ID, func(x *store.Submission) {
		x.Status = status
		x.FinishedAt = &finished
	})

	if status == store.StatusPassed && req.kind == store.KindPush {
		repo, _ = s.store.UpdateRepo(repo.ID, func(r *store.Repo) {
			for _, st := range stages {
				if _, done := r.CompletedStages[st.Slug]; !done {
					r.CompletedStages[st.Slug] = finished
				}
			}
			if next := c.NextStage(current.Slug); next != nil {
				r.CurrentStage = next.Slug
			}
		})
	}

	s.footer(c, repo, current, req.kind, status, out)
	s.hub.publish(Event{Type: "submission", RepoID: repo.ID, Submission: sub})
	s.hub.publish(Event{Type: "repo", RepoID: repo.ID, Repo: s.newRepoView(nil, repo)})
	return status, nil
}

func (s *Server) execute(ctx context.Context, c *course.Course, repo *store.Repo, current *course.Stage, stages []*course.Stage, req runRequest, out io.Writer) store.SubmissionStatus {
	fail := func(format string, args ...any) store.SubmissionStatus {
		fmt.Fprintf(out, "%s"+format+"%s\n", append(append([]any{ansiRed}, args...), ansiReset)...)
		return store.StatusError
	}

	fmt.Fprintf(out, "%sRunning tests on your code. Logs should appear shortly...%s\n", ansiDim, ansiReset)

	testerDir, err := tester.Resolve(c)
	if err != nil {
		return fail("%v", err)
	}
	dir, err := os.MkdirTemp("", "opencrafters-run-")
	if err != nil {
		return fail("%v", err)
	}
	defer os.RemoveAll(dir)
	if err := req.prepare(dir); err != nil {
		return fail("could not prepare your code: %v", err)
	}

	passed, err := tester.Execute(ctx, tester.Job{
		Course: c, Language: repo.Language, TesterDir: testerDir, CodeDir: dir, Stages: stages, Out: out,
		CacheDir: s.cacheDir(repo.ID),
	})
	if err != nil {
		return fail("%v", err)
	}
	if passed {
		return store.StatusPassed
	}
	return store.StatusFailed
}

func (s *Server) footer(c *course.Course, repo *store.Repo, current *course.Stage, kind store.SubmissionKind, status store.SubmissionStatus, out io.Writer) {
	stageURL := fmt.Sprintf("%s/repos/%s/stages/%s", s.baseURL, repo.ID, current.Slug)
	fmt.Fprintln(out)
	switch status {
	case store.StatusPassed:
		fmt.Fprintf(out, "%s%sTest passed. Congrats!%s\n\n", ansiBold, ansiGreen, ansiReset)
		if kind == store.KindTest {
			fmt.Fprintf(out, "Run %sopencrafters submit%s to submit your solution and move to the next stage.\n", ansiBold, ansiReset)
			return
		}
		if next := c.NextStage(current.Slug); next != nil {
			fmt.Fprintf(out, "Next up: %sStage #%d: %s%s\n", ansiBold, next.Number, next.Name, ansiReset)
			fmt.Fprintf(out, "Read the instructions: %s/repos/%s/stages/%s\n", s.baseURL, repo.ID, next.Slug)
		} else {
			fmt.Fprintf(out, "%sYou've completed every stage of %s!%s\n", ansiGreen, c.Name, ansiReset)
		}
		fmt.Fprintf(out, "Want feedback on this stage's code? Run %s/opencrafters-review %d%s in Claude Code.\n", ansiBold, current.Number, ansiReset)
	case store.StatusFailed:
		fmt.Fprintf(out, "%s%sTest failed.%s Check the logs above for details.\n\n", ansiBold, ansiRed, ansiReset)
		fmt.Fprintf(out, "Stage instructions: %s\n", stageURL)
	default:
		fmt.Fprintf(out, "%sThe test run could not complete.%s\n", ansiYellow, ansiReset)
	}
}

func streamHeaders(w http.ResponseWriter) {
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	w.Header().Set("Cache-Control", "no-cache")
	w.Header().Set("X-Accel-Buffering", "no")
	w.Header().Set("Trailer", StatusTrailer)
	w.WriteHeader(http.StatusOK)
}

// handlePushSubmission is called by the post-receive hook after a push.
func (s *Server) handlePushSubmission(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.store.Repo(id); !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return
	}
	var body struct {
		Commit string `json:"commit"`
	}
	if err := json.NewDecoder(r.Body).Decode(&body); err != nil || body.Commit == "" {
		writeError(w, http.StatusBadRequest, "expected {\"commit\": \"<sha>\"}")
		return
	}
	streamHeaders(w)
	bare := s.bareDir(id)
	status, err := s.run(context.WithoutCancel(r.Context()), runRequest{
		repoID:   id,
		kind:     store.KindPush,
		commit:   body.Commit,
		previous: true,
		prepare:  func(dir string) error { return gitrepo.Export(bare, body.Commit, dir) },
	}, &streamWriter{w: w})
	if err != nil {
		fmt.Fprintf(w, "%s%v%s\n", ansiRed, err, ansiReset)
	}
	w.Header().Set(StatusTrailer, string(status))
}

// handleTestRun is called by `opencrafters test` with a tarball of the working tree.
func (s *Server) handleTestRun(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")
	if _, ok := s.store.Repo(id); !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return
	}
	upload, err := os.CreateTemp("", "opencrafters-upload-*.tar.gz")
	if err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	defer os.Remove(upload.Name())
	defer upload.Close()
	if _, err := io.Copy(upload, http.MaxBytesReader(w, r.Body, 512<<20)); err != nil {
		writeError(w, http.StatusBadRequest, "reading upload: %v", err)
		return
	}
	previous := r.URL.Query().Get("previous")
	streamHeaders(w)
	status, err := s.run(r.Context(), runRequest{
		repoID:   id,
		kind:     store.KindTest,
		previous: previous == "1" || strings.EqualFold(previous, "true"),
		prepare: func(dir string) error {
			if _, err := upload.Seek(0, io.SeekStart); err != nil {
				return err
			}
			return archive.ExtractTarGz(upload, dir)
		},
	}, &streamWriter{w: w})
	if err != nil {
		fmt.Fprintf(w, "%s%v%s\n", ansiRed, err, ansiReset)
	}
	w.Header().Set(StatusTrailer, string(status))
}
