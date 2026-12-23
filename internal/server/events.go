package server

import (
	"encoding/json"
	"sync"
	"unicode/utf8"
)

// Event is sent to browsers over server-sent events.
type Event struct {
	Type       string `json:"type"` // "log", "submission", "repo", "review"
	RepoID     string `json:"repo_id"`
	Submission any    `json:"submission,omitempty"`
	Repo       any    `json:"repo,omitempty"`
	Stage      string `json:"stage,omitempty"` // for "review" events

	// For "log" events: a chunk of output starting at Offset bytes into the log.
	SubmissionID string `json:"submission_id,omitempty"`
	Offset       int64  `json:"offset"`
	Length       int    `json:"length,omitempty"` // bytes
	Data         string `json:"data,omitempty"`
}

// hub fans events out to subscribers of a repo.
type hub struct {
	mu   sync.Mutex
	subs map[string]map[chan []byte]struct{}
}

func newHub() *hub { return &hub{subs: map[string]map[chan []byte]struct{}{}} }

func (h *hub) subscribe(repoID string) (chan []byte, func()) {
	ch := make(chan []byte, 256)
	h.mu.Lock()
	if h.subs[repoID] == nil {
		h.subs[repoID] = map[chan []byte]struct{}{}
	}
	h.subs[repoID][ch] = struct{}{}
	h.mu.Unlock()
	return ch, func() {
		h.mu.Lock()
		delete(h.subs[repoID], ch)
		h.mu.Unlock()
	}
}

func (h *hub) publish(ev Event) {
	payload, err := json.Marshal(ev)
	if err != nil {
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	for ch := range h.subs[ev.RepoID] {
		select {
		case ch <- payload:
		default: // slow subscriber: drop; the browser resyncs from the log endpoint
		}
	}
}

// logWriter publishes everything written to it as "log" events. Offsets and
// lengths are in bytes; chunks never split a UTF-8 sequence.
type logWriter struct {
	hub           *hub
	repoID, subID string
	mu            sync.Mutex
	offset        int64
	pending       []byte
}

func (w *logWriter) Write(b []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()
	w.pending = append(w.pending, b...)
	n := completeUTF8Prefix(w.pending)
	if n == 0 {
		return len(b), nil
	}
	chunk := w.pending[:n]
	w.hub.publish(Event{Type: "log", RepoID: w.repoID, SubmissionID: w.subID, Offset: w.offset, Length: n, Data: string(chunk)})
	w.offset += int64(n)
	w.pending = append([]byte(nil), w.pending[n:]...)
	return len(b), nil
}

// completeUTF8Prefix returns the length of p without a trailing partial rune.
func completeUTF8Prefix(p []byte) int {
	for j := len(p) - 1; j >= 0 && j >= len(p)-utf8.UTFMax; j-- {
		if utf8.RuneStart(p[j]) {
			if !utf8.FullRune(p[j:]) {
				return j
			}
			break
		}
	}
	return len(p)
}
