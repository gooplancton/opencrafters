// Package store persists players' repositories and submissions as JSON in
// $OPENCRAFTERS_HOME/state.json, with test logs in $OPENCRAFTERS_HOME/logs.
package store

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"time"

	"opencrafters/internal/gitrepo"
)

// Repo is a player's attempt at a course in one language, backed by a bare git repository.
type Repo struct {
	ID              string               `json:"id"`
	CourseSlug      string               `json:"course"`
	Language        string               `json:"language"`
	CreatedAt       time.Time            `json:"created_at"`
	CurrentStage    string               `json:"current_stage"`
	CompletedStages map[string]time.Time `json:"completed_stages"`
	SetupComplete   bool                 `json:"setup_complete"`
	LastPushAt      *time.Time           `json:"last_push_at,omitempty"`
}

type SubmissionKind string

const (
	KindPush SubmissionKind = "push" // git push to the default branch
	KindTest SubmissionKind = "test" // `opencrafters test` (working tree, no progression)
)

type SubmissionStatus string

const (
	StatusRunning SubmissionStatus = "running"
	StatusPassed  SubmissionStatus = "passed"
	StatusFailed  SubmissionStatus = "failed"
	StatusError   SubmissionStatus = "error"
)

// Submission is one test run against a repo.
type Submission struct {
	ID         string           `json:"id"`
	RepoID     string           `json:"repo_id"`
	Kind       SubmissionKind   `json:"kind"`
	Commit     string           `json:"commit,omitempty"`
	CommitMsg  string           `json:"commit_message,omitempty"`
	Stage      string           `json:"stage"`  // stage being worked on
	Stages     []string         `json:"stages"` // every stage the tester ran
	Status     SubmissionStatus `json:"status"`
	CreatedAt  time.Time        `json:"created_at"`
	FinishedAt *time.Time       `json:"finished_at,omitempty"`
}

// Review is AI feedback on a player's solution to one stage. It never changes
// once stored.
type Review struct {
	ID        string          `json:"id"`
	RepoID    string          `json:"repo_id"`
	Stage     string          `json:"stage"`
	Commit    string          `json:"commit"` // the code that was reviewed
	Summary   string          `json:"summary"`
	Comments  []ReviewComment `json:"comments"`
	CreatedAt time.Time       `json:"created_at"`
}

// ReviewComment is a comment on lines StartLine..EndLine of Path.
type ReviewComment struct {
	Path      string `json:"path"`
	StartLine int    `json:"start_line"`
	EndLine   int    `json:"end_line"`
	Severity  string `json:"severity"`
	Title     string `json:"title"`
	Body      string `json:"body"`
	// Snippet is the code around the comment. It is stored so the review stays
	// readable even if the player rewrites the repository's history.
	Snippet []gitrepo.Line `json:"snippet"`
}

type data struct {
	Repos       map[string]*Repo       `json:"repos"`
	Submissions map[string]*Submission `json:"submissions"`
	Reviews     map[string]*Review     `json:"reviews,omitempty"`
}

// Store is safe for concurrent use. Returned values are copies.
type Store struct {
	mu   sync.Mutex
	dir  string
	data data
}

// Open loads (or initialises) the store in dir.
func Open(dir string) (*Store, error) {
	if err := os.MkdirAll(filepath.Join(dir, "logs"), 0o755); err != nil {
		return nil, err
	}
	s := &Store{dir: dir, data: data{Repos: map[string]*Repo{}, Submissions: map[string]*Submission{}}}
	raw, err := os.ReadFile(s.path())
	if err == nil {
		if err := json.Unmarshal(raw, &s.data); err != nil {
			return nil, fmt.Errorf("corrupt %s: %w", s.path(), err)
		}
	} else if !os.IsNotExist(err) {
		return nil, err
	}
	if s.data.Repos == nil {
		s.data.Repos = map[string]*Repo{}
	}
	if s.data.Submissions == nil {
		s.data.Submissions = map[string]*Submission{}
	}
	if s.data.Reviews == nil {
		s.data.Reviews = map[string]*Review{}
	}
	// Runs interrupted by a server restart will never finish.
	for _, sub := range s.data.Submissions {
		if sub.Status == StatusRunning {
			sub.Status = StatusError
		}
	}
	return s, nil
}

func (s *Store) path() string { return filepath.Join(s.dir, "state.json") }

// LogPath is where a submission's log is written.
func (s *Store) LogPath(submissionID string) string {
	return filepath.Join(s.dir, "logs", submissionID+".log")
}

func (s *Store) saveLocked() error {
	raw, err := json.MarshalIndent(s.data, "", "  ")
	if err != nil {
		return err
	}
	tmp := s.path() + ".tmp"
	if err := os.WriteFile(tmp, raw, 0o644); err != nil {
		return err
	}
	return os.Rename(tmp, s.path())
}

// NewID returns a short random hex id.
func NewID(n int) string {
	b := make([]byte, n)
	_, _ = rand.Read(b)
	return hex.EncodeToString(b)
}

func copyRepo(r *Repo) *Repo {
	c := *r
	c.CompletedStages = make(map[string]time.Time, len(r.CompletedStages))
	for k, v := range r.CompletedStages {
		c.CompletedStages[k] = v
	}
	return &c
}

func copySubmission(sub *Submission) *Submission {
	c := *sub
	c.Stages = append([]string(nil), sub.Stages...)
	return &c
}

// CreateRepo stores a new repo.
func (s *Store) CreateRepo(r *Repo) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if _, exists := s.data.Repos[r.ID]; exists {
		return fmt.Errorf("repo %s already exists", r.ID)
	}
	if r.CompletedStages == nil {
		r.CompletedStages = map[string]time.Time{}
	}
	s.data.Repos[r.ID] = copyRepo(r)
	return s.saveLocked()
}

func (s *Store) Repo(id string) (*Repo, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, ok := s.data.Repos[id]
	if !ok {
		return nil, false
	}
	return copyRepo(r), true
}

// Repos lists repos, most recently created first.
func (s *Store) Repos() []*Repo {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]*Repo, 0, len(s.data.Repos))
	for _, r := range s.data.Repos {
		out = append(out, copyRepo(r))
	}
	sort.Slice(out, func(i, j int) bool { return out[i].CreatedAt.After(out[j].CreatedAt) })
	return out
}

// UpdateRepo applies fn to the stored repo and saves.
func (s *Store) UpdateRepo(id string, fn func(*Repo)) (*Repo, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	r, ok := s.data.Repos[id]
	if !ok {
		return nil, fmt.Errorf("repo %s not found", id)
	}
	fn(r)
	return copyRepo(r), s.saveLocked()
}

// DeleteRepo removes a repo, its reviews, its submissions and their logs.
func (s *Store) DeleteRepo(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	delete(s.data.Repos, id)
	for sid, sub := range s.data.Submissions {
		if sub.RepoID == id {
			delete(s.data.Submissions, sid)
			_ = os.Remove(s.LogPath(sid))
		}
	}
	for rid, rev := range s.data.Reviews {
		if rev.RepoID == id {
			delete(s.data.Reviews, rid)
		}
	}
	return s.saveLocked()
}

func (s *Store) CreateSubmission(sub *Submission) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.data.Submissions[sub.ID] = copySubmission(sub)
	return s.saveLocked()
}

func (s *Store) Submission(id string) (*Submission, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sub, ok := s.data.Submissions[id]
	if !ok {
		return nil, false
	}
	return copySubmission(sub), true
}

func (s *Store) UpdateSubmission(id string, fn func(*Submission)) (*Submission, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	sub, ok := s.data.Submissions[id]
	if !ok {
		return nil, fmt.Errorf("submission %s not found", id)
	}
	fn(sub)
	return copySubmission(sub), s.saveLocked()
}

// Submissions lists a repo's submissions, newest first, at most limit (0 = all).
func (s *Store) Submissions(repoID string, limit int) []*Submission {
	s.mu.Lock()
	defer s.mu.Unlock()
	var out []*Submission
	for _, sub := range s.data.Submissions {
		if sub.RepoID == repoID {
			out = append(out, copySubmission(sub))
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].CreatedAt.After(out[j].CreatedAt) })
	if limit > 0 && len(out) > limit {
		out = out[:limit]
	}
	return out
}

func (s *Store) CreateReview(rev *Review) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if _, ok := s.data.Repos[rev.RepoID]; !ok {
		return fmt.Errorf("repo %s not found", rev.RepoID)
	}
	c := *rev
	s.data.Reviews[rev.ID] = &c
	return s.saveLocked()
}

// Reviews lists a repo's reviews, newest first.
func (s *Store) Reviews(repoID string) []*Review {
	s.mu.Lock()
	defer s.mu.Unlock()
	var out []*Review
	for _, rev := range s.data.Reviews {
		if rev.RepoID == repoID {
			c := *rev
			out = append(out, &c)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].CreatedAt.After(out[j].CreatedAt) })
	return out
}
