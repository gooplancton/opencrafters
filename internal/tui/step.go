package tui

import (
	"fmt"
	"strings"

	"opencrafters/internal/actions"
	"opencrafters/internal/state"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

type testResult int

const (
	testResultNone testResult = iota
	testResultPassed
	testResultFailed
	testResultError
)

type stepModel struct {
	appState       *state.AppState
	stepID         string
	showHints      bool
	lastTestResult testResult
	width          int
	height         int
}

func newStepModel(s *state.AppState, stepID string) stepModel {
	return stepModel{appState: s, stepID: stepID}
}

func (m stepModel) Init() tea.Cmd { return nil }

func (m stepModel) Update(msg tea.Msg) (stepModel, tea.Cmd) {
	s := m.appState
	switch msg := msg.(type) {
	case tea.KeyMsg:
		switch msg.String() {
		case "esc", "b":
			return m, func() tea.Msg { return navigateToOverviewMsg{} }

		case "h":
			m.showHints = !m.showHints

		case "t":
			stepID := m.stepID
			appState := m.appState
			return m, tea.Batch(
				func() tea.Msg { return navigateToTestOutputMsg{stepID: stepID} },
				func() tea.Msg {
					var buf strings.Builder
					outcome, err := actions.RunTest(appState, stepID, "", &buf, false)
					return testFinishedMsg{stepID: stepID, output: buf.String(), outcome: outcome, err: err}
				},
			)

		case "left", "p":
			if prev := s.PrevStep(m.stepID); prev != nil {
				id := prev.ID
				return m, func() tea.Msg { return navigateToStepMsg{stepID: id} }
			}

		case "right", "n":
			if next := s.NextStep(m.stepID); next != nil {
				id := next.ID
				return m, func() tea.Msg { return navigateToStepMsg{stepID: id} }
			}
		}
	}
	return m, nil
}

func (m stepModel) View() string {
	s := m.appState
	step := s.StepByID(m.stepID)
	if step == nil {
		return "Step not found."
	}

	contentWidth := m.width - 4 // account for Padding(1,2) applied by the root view
	if contentWidth <= 0 {
		contentWidth = 76
	}
	if contentWidth > 96 {
		contentWidth = 96
	}
	wrap := lipgloss.NewStyle().Width(contentWidth)

	var b strings.Builder

	// ── Breadcrumb ────────────────────────────────────────────────────────────
	b.WriteString(styleMuted.Render(s.Config.Name) + "\n\n")

	// ── Step header ───────────────────────────────────────────────────────────
	b.WriteString(styleTitle.Render(step.Name) + "\n")

	stars := styleMuted.Render(difficultyStars(step.Difficulty))
	b.WriteString(fmt.Sprintf("%s (%d/5)", stars, step.Difficulty))
	if s.Progression.Progress[step.ID] == 1 {
		b.WriteString("   " + styleSuccess.Render("✓ Completed"))
	}
	b.WriteString("\n\n")

	// ── Description ───────────────────────────────────────────────────────────
	b.WriteString(wrap.Render(strings.TrimSpace(step.Description)))
	b.WriteString("\n")

	// ── Hints ─────────────────────────────────────────────────────────────────
	if len(step.Hints) > 0 {
		b.WriteString("\n")
		if m.showHints {
			hintWrap := lipgloss.NewStyle().Width(contentWidth - 4)
			b.WriteString(styleLabel.Render("Hints:") + "\n")
			for i, hint := range step.Hints {
				b.WriteString(hintWrap.Render(fmt.Sprintf("  %d. %s", i+1, hint)))
				b.WriteString("\n")
			}
		} else {
			b.WriteString(styleMuted.Render("Hints hidden — press h to reveal"))
		}
	}

	// ── Last test result ──────────────────────────────────────────────────────
	b.WriteString("\n\n")
	switch m.lastTestResult {
	case testResultPassed:
		b.WriteString(styleSuccess.Render("✓  Tests passed!"))
	case testResultFailed:
		b.WriteString(styleDanger.Render("✗  Tests failed — keep going!"))
	case testResultError:
		b.WriteString(styleDanger.Render("⚠  Could not run tests."))
	}

	// ── Divider ───────────────────────────────────────────────────────────────
	width := m.width - 4
	if width <= 0 {
		width = 76
	}
	if width > 96 {
		width = 96
	}
	b.WriteString("\n\n" + styleMuted.Render(strings.Repeat("─", width)) + "\n")

	// ── Help bar ──────────────────────────────────────────────────────────────
	helpPairs := []string{"t", "test", "h", "hints"}
	if s.PrevStep(m.stepID) != nil {
		helpPairs = append(helpPairs, "←/p", "prev")
	}
	if s.NextStep(m.stepID) != nil {
		helpPairs = append(helpPairs, "→/n", "next")
	}
	helpPairs = append(helpPairs, "esc", "back", "q", "quit")
	b.WriteString(helpBar(helpPairs...))

	return b.String()
}
