package state

import (
	"fmt"
	"os"

	"gopkg.in/yaml.v3"
)

// StepByID returns the step with the given ID, or nil if not found.
func (s *AppState) StepByID(id string) *Step {
	for i := range s.Config.Steps {
		if s.Config.Steps[i].ID == id {
			return &s.Config.Steps[i]
		}
	}
	return nil
}

// CurrentStep returns the step the user is currently on.
func (s *AppState) CurrentStep() *Step {
	return s.StepByID(s.Progression.CurrentStep)
}

func (s *AppState) stepIndex(id string) int {
	for i, step := range s.Config.Steps {
		if step.ID == id {
			return i
		}
	}
	return -1
}

// StepsUpTo returns all steps from the beginning up to and including the step
// with the given ID. Returns nil if the ID is not found.
func (s *AppState) StepsUpTo(id string) []*Step {
	var steps []*Step
	for i := range s.Config.Steps {
		steps = append(steps, &s.Config.Steps[i])
		if s.Config.Steps[i].ID == id {
			return steps
		}
	}
	return nil
}

// PrevStep returns the step before beforeID, or nil if it is the first step.
func (s *AppState) PrevStep(beforeID string) *Step {
	idx := s.stepIndex(beforeID)
	if idx <= 0 {
		return nil
	}
	return &s.Config.Steps[idx-1]
}

// NextStep returns the step after afterID, or nil if it is the last step.
func (s *AppState) NextStep(afterID string) *Step {
	idx := s.stepIndex(afterID)
	if idx < 0 || idx+1 >= len(s.Config.Steps) {
		return nil
	}
	return &s.Config.Steps[idx+1]
}

// EffectiveLanguage resolves which language to use, with override taking
// precedence over the user's preferred language. Returns the name and config.
func (s *AppState) EffectiveLanguage(override string) (string, *Language, error) {
	name := override
	if name == "" {
		name = s.Progression.PreferredLanguage
	}
	if name == "" {
		return "", nil, fmt.Errorf("no language set; use --language or run 'opencrafters set-language <lang>'")
	}
	lang, ok := s.Config.Languages[name]
	if !ok {
		return "", nil, fmt.Errorf("language %q is not supported by this challenge", name)
	}
	return name, &lang, nil
}

// CompleteStep marks the given step as done and advances currentStep.
func (s *AppState) CompleteStep(stepID string) {
	s.Progression.Progress[stepID] = 1
	if next := s.NextStep(stepID); next != nil {
		s.Progression.CurrentStep = next.ID
	}
}

// SaveProgression writes the current progression back to disk.
func (s *AppState) SaveProgression() error {
	data, err := yaml.Marshal(s.Progression)
	if err != nil {
		return fmt.Errorf("failed to marshal progression: %w", err)
	}
	if err := os.WriteFile(s.ProgressionPath, data, 0644); err != nil {
		return fmt.Errorf("failed to write %s: %w", s.ProgressionPath, err)
	}
	return nil
}
