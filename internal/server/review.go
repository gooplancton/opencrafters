package server

import (
	_ "embed"
	"encoding/json"
	"fmt"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"time"

	"opencrafters/internal/course"
	"opencrafters/internal/gitrepo"
	"opencrafters/internal/store"
)

// AI feedback on solved stages. The player's own AI tool writes the review: it
// reads the review context, then posts comments back. The server only decides
// which code belongs to a stage, checks the comments and shows them.

// ReviewCommandPath is where the slash command lives in a player's repository.
const ReviewCommandPath = ".claude/commands/opencrafters-review.md"

// ReviewCommand is the /opencrafters-review command for Claude Code. It only
// points at the CLI, so that improvements to the guide reach old repositories.
//
//go:embed review_command.md
var ReviewCommand string

//go:embed review_guide.md
var reviewGuide string

const (
	maxReviewComments = 30
	maxCommentLines   = 40
	snippetContext    = 3 // lines of code shown around a comment
)

var reviewSeverities = []string{"important", "suggestion", "nit"}

// reviewTarget is a completed stage and the code that solved it.
type reviewTarget struct {
	repo   *store.Repo
	course *course.Course
	stage  *course.Stage
	bare   string
	base   string // the code before the stage: the previous passing push, or the starter code
	commit string // the push that solved the stage
}

// completedStage resolves the {id} and {stage} of a request. The stage can be
// a slug, a number, or "latest" for the last one completed. It writes the
// error response itself and returns nil if there is no such completed stage.
func (s *Server) completedStage(w http.ResponseWriter, r *http.Request) *reviewTarget {
	repo, ok := s.store.Repo(r.PathValue("id"))
	if !ok {
		writeError(w, http.StatusNotFound, "repository not found")
		return nil
	}
	c := s.course(repo.CourseSlug)
	if c == nil {
		writeError(w, http.StatusNotFound, "course %q is not loaded by this server", repo.CourseSlug)
		return nil
	}
	want := r.PathValue("stage")
	var stage *course.Stage
	for _, st := range c.Stages {
		_, done := repo.CompletedStages[st.Slug]
		if want == "latest" && done || want == st.Slug || want == strconv.Itoa(st.Number) {
			stage = st
		}
	}
	if stage == nil {
		if want == "latest" {
			writeError(w, http.StatusConflict, "you haven't completed a stage yet: feedback is for solved stages")
		} else {
			writeError(w, http.StatusNotFound, "%s has no stage %q", c.Name, want)
		}
		return nil
	}
	if _, done := repo.CompletedStages[stage.Slug]; !done {
		writeError(w, http.StatusConflict, "stage #%d (%s) isn't completed yet: feedback is for solved stages", stage.Number, stage.Name)
		return nil
	}
	return &reviewTarget{repo: repo, course: c, stage: stage, bare: s.bareDir(repo.ID)}
}

// reviewTarget is completedStage plus the commits that hold the solution.
func (s *Server) reviewTarget(w http.ResponseWriter, r *http.Request) *reviewTarget {
	t := s.completedStage(w, r)
	if t == nil {
		return nil
	}
	// Passing pushes, newest first. A force push can leave some without a commit.
	pushes := slices.DeleteFunc(s.store.Submissions(t.repo.ID, 0), func(sub *store.Submission) bool {
		return sub.Kind != store.KindPush || sub.Status != store.StatusPassed || !gitrepo.HasCommit(t.bare, sub.Commit)
	})
	var solved, fallback *store.Submission
	for _, sub := range pushes {
		if sub.Stage == t.stage.Slug && solved == nil {
			solved = sub
		}
		if slices.Contains(sub.Stages, t.stage.Slug) {
			fallback = sub // the earliest push that covered the stage
		}
	}
	if solved == nil {
		solved = fallback
	}
	if solved == nil {
		writeError(w, http.StatusConflict, "the code that solved stage #%d is no longer in the repository: push again to have it reviewed", t.stage.Number)
		return nil
	}
	t.commit = solved.Commit
	for _, sub := range pushes {
		if sub.Stage != t.stage.Slug && sub.CreatedAt.Before(solved.CreatedAt) {
			t.base = sub.Commit
			break
		}
	}
	if t.base == "" {
		base, err := gitrepo.FirstCommit(t.bare, t.commit)
		if err != nil {
			writeError(w, http.StatusInternalServerError, "%v", err)
			return nil
		}
		t.base = base
	}
	return t
}

// handleReviewContext returns, as Markdown, everything an AI needs to review a stage.
func (s *Server) handleReviewContext(w http.ResponseWriter, r *http.Request) {
	t := s.reviewTarget(w, r)
	if t == nil {
		return
	}
	files, err := gitrepo.ChangedFiles(t.bare, t.base, t.commit)
	if err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	files = slices.DeleteFunc(files, func(f gitrepo.FileChange) bool { return f.Path == ReviewCommandPath })
	var changes strings.Builder
	if len(files) == 0 {
		changes.WriteString("\nThis stage passed without any change to the code. Review the parts of the existing code that make it pass.\n")
	} else {
		changes.WriteString("\nFiles changed to solve this stage:\n\n")
	}
	for _, f := range files {
		switch {
		case f.Deleted:
			fmt.Fprintf(&changes, "- `%s` (deleted)\n", f.Path)
		case f.Binary:
			fmt.Fprintf(&changes, "- `%s` (binary)\n", f.Path)
		default:
			fmt.Fprintf(&changes, "- `%s` (+%d -%d)\n", f.Path, f.Added, f.Removed)
		}
	}
	latest := ""
	if head, err := gitrepo.Head(t.bare); err == nil && head != t.commit {
		latest = fmt.Sprintf("\nThe person has pushed newer code since. Before you report something, check that it still applies with `opencrafters review code --latest %d <path>`, and leave it out if it was already fixed.\n", t.stage.Number)
	}
	// The names of later stages let the reviewer recognise code that works ahead.
	var later strings.Builder
	for _, st := range t.course.Stages {
		if st.Number > t.stage.Number {
			fmt.Fprintf(&later, "- %s\n", st.Name)
		}
	}
	laterSection := ""
	if later.Len() > 0 {
		laterSection = "## Later stages\n\nThis list is only for you, to recognise code that works ahead. Don't mention these stages in the review.\n\n" + later.String() + "\n"
	}
	description, err := t.course.DescriptionMarkdown(t.stage, t.repo.Language)
	if err != nil {
		description = t.stage.MarketingMD
	}
	lang := course.LookupLanguage(t.repo.Language)
	w.Header().Set("Content-Type", "text/markdown; charset=utf-8")
	_, _ = strings.NewReplacer(
		"{{number}}", strconv.Itoa(t.stage.Number),
		"{{stage_name}}", t.stage.Name,
		"{{course_name}}", t.course.Name,
		"{{language_name}}", lang.Name,
		"{{commit}}", t.commit,
		"{{changes}}", strings.TrimRight(changes.String(), "\n"),
		"{{latest}}", latest,
		"{{later}}", laterSection,
		"{{description}}", strings.TrimSpace(description),
	).WriteString(w, reviewGuide)
}

// handleReviewCode returns a file with line numbers and change markers, as
// text. With latest=1 it shows the newest push instead of the reviewed one.
func (s *Server) handleReviewCode(w http.ResponseWriter, r *http.Request) {
	t := s.reviewTarget(w, r)
	if t == nil {
		return
	}
	base, commit := t.base, t.commit
	if r.URL.Query().Get("latest") == "1" {
		head, err := gitrepo.Head(t.bare)
		if err != nil {
			writeError(w, http.StatusInternalServerError, "%v", err)
			return
		}
		base, commit = head, head
	}
	lines, err := gitrepo.AnnotatedFile(t.bare, base, commit, r.URL.Query().Get("path"))
	if err != nil {
		writeError(w, http.StatusNotFound, "%v", err)
		return
	}
	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	marks := map[string]string{"added": "+", "removed": "-", "": " "}
	for _, l := range lines {
		number := ""
		if l.Number > 0 {
			number = strconv.Itoa(l.Number)
		}
		fmt.Fprintf(w, "%5s %s %s\n", number, marks[l.Kind], l.Text)
	}
}

type reviewCommentView struct {
	store.ReviewComment
	TitleHTML string `json:"title_html"`
	BodyHTML  string `json:"body_html"`
	Changed   bool   `json:"changed"` // the lines were edited in a later push
}

type reviewView struct {
	ID          string              `json:"id"`
	Commit      string              `json:"commit"`
	CreatedAt   time.Time           `json:"created_at"`
	SummaryHTML string              `json:"summary_html"`
	Comments    []reviewCommentView `json:"comments"`
}

func (s *Server) handleListReviews(w http.ResponseWriter, r *http.Request) {
	t := s.completedStage(w, r)
	if t == nil {
		return
	}
	head, headErr := gitrepo.Head(t.bare)
	out := []reviewView{}
	for _, rev := range s.store.Reviews(t.repo.ID) {
		if rev.Stage != t.stage.Slug {
			continue
		}
		v := reviewView{
			ID: rev.ID, Commit: rev.Commit, CreatedAt: rev.CreatedAt,
			SummaryHTML: course.UntrustedMarkdownToHTML(rev.Summary),
			Comments:    []reviewCommentView{},
		}
		for _, cm := range rev.Comments {
			title := strings.TrimSpace(course.UntrustedMarkdownToHTML(cm.Title))
			cv := reviewCommentView{
				ReviewComment: cm,
				TitleHTML:     strings.TrimSuffix(strings.TrimPrefix(title, "<p>"), "</p>"),
				BodyHTML:      course.UntrustedMarkdownToHTML(cm.Body),
			}
			if headErr == nil && head != rev.Commit {
				cv.Changed, _ = gitrepo.LinesChanged(t.bare, rev.Commit, head, cm.Path, cm.StartLine, cm.EndLine)
			}
			v.Comments = append(v.Comments, cv)
		}
		out = append(out, v)
	}
	writeJSON(w, http.StatusOK, out)
}

func (s *Server) handleCreateReview(w http.ResponseWriter, r *http.Request) {
	t := s.reviewTarget(w, r)
	if t == nil {
		return
	}
	var req struct {
		Commit   string                `json:"commit"`
		Summary  string                `json:"summary"`
		Comments []store.ReviewComment `json:"comments"`
	}
	dec := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, "the review is not valid JSON: %v", err)
		return
	}
	if req.Commit != t.commit {
		writeError(w, http.StatusBadRequest, "commit must be %s, the push that solved stage #%d", t.commit, t.stage.Number)
		return
	}

	// Report every mistake at once, so the reviewer can fix them in one go.
	var problems []string
	if strings.TrimSpace(req.Summary) == "" {
		problems = append(problems, "summary is empty")
	}
	if len(req.Comments) > maxReviewComments {
		problems = append(problems, fmt.Sprintf("there are %d comments, and the limit is %d", len(req.Comments), maxReviewComments))
		req.Comments = nil
	}
	for i := range req.Comments {
		if err := s.checkComment(t, &req.Comments[i]); err != nil {
			problems = append(problems, fmt.Sprintf("comments[%d]: %v", i, err))
		}
	}
	if len(problems) > 0 {
		writeError(w, http.StatusBadRequest, "the review was not posted:\n- %s", strings.Join(problems, "\n- "))
		return
	}

	rev := &store.Review{
		ID: store.NewID(8), RepoID: t.repo.ID, Stage: t.stage.Slug, Commit: t.commit,
		Summary: req.Summary, Comments: req.Comments, CreatedAt: time.Now(),
	}
	if err := s.store.CreateReview(rev); err != nil {
		writeError(w, http.StatusInternalServerError, "%v", err)
		return
	}
	s.hub.publish(Event{Type: "repo", RepoID: t.repo.ID, Repo: s.newRepoView(nil, t.repo)})
	s.hub.publish(Event{Type: "review", RepoID: t.repo.ID, Stage: t.stage.Slug})
	writeJSON(w, http.StatusCreated, map[string]any{
		"id":       rev.ID,
		"comments": len(rev.Comments),
		"url":      fmt.Sprintf("%s/repos/%s/stages/%s/feedback", s.publicURL(r), t.repo.ID, t.stage.Slug),
	})
}

// checkComment validates a comment and attaches the code it is about.
func (s *Server) checkComment(t *reviewTarget, cm *store.ReviewComment) error {
	cm.Snippet = nil
	if strings.TrimSpace(cm.Title) == "" || strings.TrimSpace(cm.Body) == "" {
		return fmt.Errorf("title and body are both required")
	}
	if !slices.Contains(reviewSeverities, cm.Severity) {
		return fmt.Errorf("severity must be one of %s, not %q", strings.Join(reviewSeverities, ", "), cm.Severity)
	}
	if !gitrepo.IsFile(t.bare, t.commit, cm.Path) {
		return fmt.Errorf("%q is not a file in the reviewed commit", cm.Path)
	}
	all, err := gitrepo.AnnotatedFile(t.bare, t.base, t.commit, cm.Path)
	if err != nil {
		return err
	}
	var lines []gitrepo.Line
	for _, l := range all {
		if l.Number > 0 {
			lines = append(lines, l)
		}
	}
	if cm.EndLine == 0 {
		cm.EndLine = cm.StartLine
	}
	if cm.StartLine < 1 || cm.EndLine < cm.StartLine || cm.EndLine > len(lines) {
		return fmt.Errorf("lines %d-%d don't exist: %s has %d lines", cm.StartLine, cm.EndLine, cm.Path, len(lines))
	}
	if n := cm.EndLine - cm.StartLine + 1; n > maxCommentLines {
		return fmt.Errorf("it covers %d lines: point at the %d or fewer that matter most", n, maxCommentLines)
	}
	cm.Snippet = lines[max(0, cm.StartLine-1-snippetContext):min(len(lines), cm.EndLine+snippetContext)]
	return nil
}
