package tui

import (
	"strings"

	"github.com/charmbracelet/lipgloss"
)

var (
	clrPrimary = lipgloss.AdaptiveColor{Light: "#5C4AE4", Dark: "#7C5DFA"}
	clrSuccess = lipgloss.AdaptiveColor{Light: "#16A34A", Dark: "#4ADE80"}
	clrDanger  = lipgloss.AdaptiveColor{Light: "#DC2626", Dark: "#F87171"}
	clrMuted   = lipgloss.AdaptiveColor{Light: "#6B7280", Dark: "#9CA3AF"}

	styleTitle   = lipgloss.NewStyle().Bold(true)
	styleLabel   = lipgloss.NewStyle().Bold(true).Foreground(clrPrimary)
	styleMuted   = lipgloss.NewStyle().Foreground(clrMuted)
	styleSuccess = lipgloss.NewStyle().Foreground(clrSuccess)
	styleDanger  = lipgloss.NewStyle().Foreground(clrDanger)
	styleBold    = lipgloss.NewStyle().Bold(true)

	styleBox = lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderForeground(clrPrimary).
			Padding(0, 2)

	styleHelpKey = lipgloss.NewStyle().Bold(true).Foreground(clrMuted)
	styleHelp    = lipgloss.NewStyle().Foreground(clrMuted)
)

func difficultyStars(d int) string {
	if d < 1 {
		d = 1
	}
	if d > 5 {
		d = 5
	}
	return strings.Repeat("★", d) + strings.Repeat("☆", 5-d)
}

// helpBar renders a series of key/description pairs into a muted help line.
// Pass alternating key, description strings.
func helpBar(pairs ...string) string {
	var parts []string
	for i := 0; i+1 < len(pairs); i += 2 {
		parts = append(parts, styleHelpKey.Render(pairs[i])+" "+pairs[i+1])
	}
	return styleHelp.Render(strings.Join(parts, "   "))
}
