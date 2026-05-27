package tui

import (
	"strings"

	tea "github.com/charmbracelet/bubbletea"
)

type testOutputModel struct {
	stepID    string
	lines     []string
	running   bool
	scrollTop int
	width     int
	height    int
}

func newTestOutputModel(stepID string, width, height int) testOutputModel {
	return testOutputModel{
		stepID:  stepID,
		running: true,
		width:   width,
		height:  height,
	}
}

func (m testOutputModel) Init() tea.Cmd { return nil }

func (m testOutputModel) Update(msg tea.Msg) (testOutputModel, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.KeyMsg:
		switch msg.String() {
		case "esc", "b":
			return m, func() tea.Msg { return navigateBackToStepMsg{} }
		case "up", "k":
			if m.scrollTop > 0 {
				m.scrollTop--
			}
		case "down", "j":
			limit := max(0, len(m.lines)-m.contentHeight())
			if m.scrollTop < limit {
				m.scrollTop++
			}
		}
	}
	return m, nil
}

func (m testOutputModel) contentHeight() int {
	h := m.height - 6 // padding (2) + divider (1) + help bar (1) + blank lines (2)
	if h < 1 {
		return 1
	}
	return h
}

func (m testOutputModel) View() string {
	if m.running {
		return styleMuted.Render("\n\n  Running tests...")
	}

	contentHeight := m.contentHeight()
	start := m.scrollTop
	end := min(start+contentHeight, len(m.lines))

	var b strings.Builder
	b.WriteString(strings.Join(m.lines[start:end], "\n"))

	divWidth := m.width - 4
	if divWidth <= 0 {
		divWidth = 76
	}
	if divWidth > 96 {
		divWidth = 96
	}
	b.WriteString("\n\n")
	b.WriteString(styleMuted.Render(strings.Repeat("─", divWidth)))
	b.WriteString("\n")

	helpPairs := []string{"esc", "back"}
	if len(m.lines) > contentHeight {
		helpPairs = append(helpPairs, "↑/↓", "scroll")
	}
	b.WriteString(helpBar(helpPairs...))

	return "\n" + b.String()
}
