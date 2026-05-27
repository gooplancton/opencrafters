package tui

import (
	"strings"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"opencrafters/internal/actions"
	"opencrafters/internal/state"
)

// ── Messages ─────────────────────────────────────────────────────────────────

type navigateToStepMsg struct{ stepID string }
type navigateToOverviewMsg struct{}
type navigateToTestOutputMsg struct{ stepID string }
type navigateBackToStepMsg struct{}

type testFinishedMsg struct {
	stepID  string
	output  string
	outcome *actions.TestOutcome
	err     error
}

// ── Root model ────────────────────────────────────────────────────────────────

type page int

const (
	overviewPage page = iota
	stepPage
	testOutputPage
)

type model struct {
	appState   *state.AppState
	page       page
	overview   overviewModel
	step       stepModel
	testOutput testOutputModel
	width      int
	height     int
}

func newModel(s *state.AppState) model {
	return model{
		appState: s,
		page:     overviewPage,
		overview: newOverviewModel(s),
		step:     newStepModel(s, s.Progression.CurrentStep),
	}
}

func (m model) Init() tea.Cmd { return nil }

func (m model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {

	case tea.WindowSizeMsg:
		m.width, m.height = msg.Width, msg.Height
		m.overview.width, m.overview.height = msg.Width, msg.Height
		m.step.width, m.step.height = msg.Width, msg.Height
		m.testOutput.width, m.testOutput.height = msg.Width, msg.Height
		return m, nil

	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "q":
			return m, tea.Quit
		}

	case navigateToStepMsg:
		m.step = newStepModel(m.appState, msg.stepID)
		m.step.width, m.step.height = m.width, m.height
		m.page = stepPage
		return m, nil

	case navigateToOverviewMsg:
		m.overview = newOverviewModel(m.appState)
		m.overview.width, m.overview.height = m.width, m.height
		m.page = overviewPage
		return m, nil

	case navigateToTestOutputMsg:
		m.testOutput = newTestOutputModel(msg.stepID, m.width, m.height)
		m.page = testOutputPage
		return m, nil

	case navigateBackToStepMsg:
		m.page = stepPage
		return m, nil

	case testFinishedMsg:
		m.testOutput.running = false
		m.testOutput.lines = strings.Split(strings.TrimRight(msg.output, "\n"), "\n")
		m.testOutput.scrollTop = max(0, len(m.testOutput.lines)-m.testOutput.contentHeight())

		// Rebuild step model so completion status reflects the new progression.
		m.step = newStepModel(m.appState, msg.stepID)
		m.step.width, m.step.height = m.width, m.height
		switch {
		case msg.err != nil || msg.outcome == nil:
			m.step.lastTestResult = testResultError
		case msg.outcome.Passed:
			m.step.lastTestResult = testResultPassed
		default:
			m.step.lastTestResult = testResultFailed
		}
		return m, nil
	}

	// Delegate to the active page.
	switch m.page {
	case overviewPage:
		var cmd tea.Cmd
		m.overview, cmd = m.overview.Update(msg)
		return m, cmd
	case stepPage:
		var cmd tea.Cmd
		m.step, cmd = m.step.Update(msg)
		return m, cmd
	case testOutputPage:
		var cmd tea.Cmd
		m.testOutput, cmd = m.testOutput.Update(msg)
		return m, cmd
	}
	return m, nil
}

func (m model) View() string {
	var content string
	switch m.page {
	case overviewPage:
		content = m.overview.View()
	case stepPage:
		content = lipgloss.NewStyle().Padding(1, 2).Render(m.step.View())
	case testOutputPage:
		content = m.testOutput.View()
	}
	return content
}

// Start loads the challenge state and launches the interactive TUI.
func Start() error {
	s, err := state.Load()
	if err != nil {
		return err
	}
	p := tea.NewProgram(newModel(s), tea.WithAltScreen())
	_, err = p.Run()
	return err
}
