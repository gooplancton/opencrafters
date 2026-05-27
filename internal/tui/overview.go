package tui

import (
	"fmt"
	"sort"
	"strings"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
	"opencrafters/internal/state"
)

type overviewModel struct {
	appState *state.AppState
	cursor   int
	width    int
	height   int
}

func newOverviewModel(s *state.AppState) overviewModel {
	cursor := 0
	for i, step := range s.Config.Steps {
		if step.ID == s.Progression.CurrentStep {
			cursor = i
			break
		}
	}
	return overviewModel{appState: s, cursor: cursor}
}

func (m overviewModel) Init() tea.Cmd { return nil }

func (m overviewModel) Update(msg tea.Msg) (overviewModel, tea.Cmd) {
	steps := m.appState.Config.Steps
	switch msg := msg.(type) {
	case tea.KeyMsg:
		switch msg.String() {
		case "up", "k":
			if m.cursor > 0 {
				m.cursor--
			}
		case "down", "j":
			if m.cursor < len(steps)-1 {
				m.cursor++
			}
		case "enter", " ":
			if len(steps) > 0 {
				id := steps[m.cursor].ID
				return m, func() tea.Msg { return navigateToStepMsg{stepID: id} }
			}
		}
	}
	return m, nil
}

func (m overviewModel) View() string {
	s := m.appState
	var b strings.Builder

	// ── Header box ────────────────────────────────────────────────────────────
	boxWidth := m.width - 6
	if boxWidth < 40 {
		boxWidth = 40
	}
	if boxWidth > 96 {
		boxWidth = 96
	}
	// styleBox has Border(1) + Padding(0,2) on each side = 6 chars overhead.
	innerWidth := boxWidth - 6
	if innerWidth < 20 {
		innerWidth = 20
	}

	boxWrap := styleBox.Width(boxWidth)

	var hdr strings.Builder
	hdr.WriteString(styleTitle.Render(s.Config.Name))
	if s.Config.Author != "" {
		hdr.WriteString("  " + styleMuted.Render("by "+s.Config.Author))
	}
	if s.Config.Description != "" {
		hdr.WriteString("\n\n" + s.Config.Description)
	}
	hdr.WriteString("\n")

	lang := s.Progression.PreferredLanguage
	if lang == "" {
		lang = styleMuted.Render("(none set)")
	}
	langs := sortedLangs(s)
	hdr.WriteString("\n" + styleLabel.Render("Language  ") + lang)
	hdr.WriteString("\n" + styleLabel.Render("Supported ") + strings.Join(langs, ", "))

	b.WriteString(boxWrap.Render(hdr.String()))
	b.WriteString("\n\n")

	// ── Step list ─────────────────────────────────────────────────────────────
	b.WriteString(styleLabel.Render("Steps") + "\n\n")

	completed := 0
	for _, step := range s.Config.Steps {
		if s.Progression.Progress[step.ID] == 1 {
			completed++
		}
	}
	total := len(s.Config.Steps)
	b.WriteString(styleMuted.Render(fmt.Sprintf("  %d / %d completed", completed, total)) + "\n\n")

	for i, step := range s.Config.Steps {
		isDone := s.Progression.Progress[step.ID] == 1
		isCurrent := step.ID == s.Progression.CurrentStep
		isSelected := i == m.cursor

		var status string
		switch {
		case isDone:
			status = styleSuccess.Render("✓")
		case isCurrent:
			status = styleLabel.Render("●")
		default:
			status = styleMuted.Render("○")
		}

		cursor := "  "
		name := step.Name
		if isSelected {
			cursor = styleLabel.Render("❯ ")
			name = styleBold.Render(name)
		}

		stars := styleMuted.Render(difficultyStars(step.Difficulty))
		b.WriteString(fmt.Sprintf("  %s %s%s  %s\n", status, cursor, name, stars))
	}

	// ── Help bar ──────────────────────────────────────────────────────────────
	b.WriteString("\n")
	b.WriteString(boxWrap.Render(helpBar("↑/↓", "navigate", "enter", "open", "q", "quit")))

	return lipgloss.NewStyle().Padding(1, 2).Render(b.String())
}

func sortedLangs(s *state.AppState) []string {
	langs := make([]string, 0, len(s.Config.Languages))
	for name := range s.Config.Languages {
		langs = append(langs, name)
	}
	sort.Strings(langs)
	return langs
}
