package main

import (
	"bytes"
	"io"
)

// terminalWriter removes what only the web app understands from test output:
// the escape sequences for waveforms, pictures and memory maps (ESC ] 77xx ; ... BEL).
// Terminals should ignore them, but newer versions of git print them as text
// when they relay a push's output.
type terminalWriter struct {
	w         io.Writer
	held      []byte // the start of what may be such a sequence
	skipping  bool   // inside of one, until BEL
	drawing   bool   // ... and it's more than a marker for hidden text (7778)
	lineStart bool
	eatLine   bool // the line had only a drawing: drop its end too
}

func newTerminalWriter(w io.Writer) *terminalWriter {
	return &terminalWriter{w: w, lineStart: true}
}

const webPrefix = "\x1b]77dd;" // d: any digit

func matchesWebPrefix(b []byte) bool {
	for i, c := range b {
		if want := webPrefix[i]; want == 'd' && (c < '0' || c > '9') || want != 'd' && c != want {
			return false
		}
	}
	return true
}

func (t *terminalWriter) Write(p []byte) (int, error) {
	out := make([]byte, 0, len(p)+len(t.held))
	emit := func(b ...byte) {
		for _, c := range b {
			if t.eatLine && c == '\n' {
				t.eatLine = false
				continue
			}
			t.eatLine = false
			out = append(out, c)
			t.lineStart = c == '\n'
		}
	}
	for i := 0; i < len(p); i++ {
		if t.skipping {
			end := bytes.IndexByte(p[i:], '\x07')
			if end < 0 {
				break
			}
			i += end
			t.skipping = false
			t.eatLine = t.drawing && t.lineStart
			continue
		}
		c := p[i]
		if len(t.held) == 0 && c != webPrefix[0] {
			emit(c)
			continue
		}
		t.held = append(t.held, c)
		if !matchesWebPrefix(t.held) {
			// Something else, such as a color. Its last byte may start a new sequence.
			held := t.held
			t.held = nil
			if c == webPrefix[0] {
				held, t.held = held[:len(held)-1], []byte{c}
			}
			emit(held...)
		} else if len(t.held) == len(webPrefix) {
			t.skipping, t.drawing = true, string(t.held[2:6]) != "7778"
			t.held = nil
		}
	}
	if _, err := t.w.Write(out); err != nil {
		return 0, err
	}
	return len(p), nil
}
