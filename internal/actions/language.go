package actions

import (
	"fmt"

	"opencrafters/internal/state"
)

// SetLanguage validates lang against the challenge config and persists it
// as the preferred language in the progression file.
func SetLanguage(s *state.AppState, lang string) error {
	if _, ok := s.Config.Languages[lang]; !ok {
		return fmt.Errorf("language %q is not supported by this challenge", lang)
	}
	s.Progression.PreferredLanguage = lang
	return s.SaveProgression()
}
