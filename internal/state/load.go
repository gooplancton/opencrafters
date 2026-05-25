package state

import (
	"fmt"
	"os"
	"path/filepath"

	"gopkg.in/yaml.v3"
)

const defaultProgressionPath = ".opencrafters/progression.yml"

// Load finds opencrafters.yml by walking up from the current directory, then
// loads the config and progression into an AppState. If the progression file
// does not exist yet, a fresh one is initialised from the config.
func Load() (*AppState, error) {
	configPath, err := findConfigFile()
	if err != nil {
		return nil, err
	}

	challengeDir := filepath.Dir(configPath)

	config, err := loadConfig(configPath)
	if err != nil {
		return nil, fmt.Errorf("failed to parse %s: %w", configPath, err)
	}

	progressionRelPath := config.Progression
	if progressionRelPath == "" {
		progressionRelPath = defaultProgressionPath
	}
	progressionPath := filepath.Join(challengeDir, progressionRelPath)

	progression, err := loadProgression(progressionPath, config)
	if err != nil {
		return nil, fmt.Errorf("failed to load progression from %s: %w", progressionPath, err)
	}

	s := &AppState{
		Config:          config,
		Progression:     progression,
		ChallengeDir:    challengeDir,
		ConfigPath:      configPath,
		ProgressionPath: progressionPath,
	}
	s.syncProgress()
	return s, nil
}

// findConfigFile walks up from the working directory until it finds opencrafters.yml.
func findConfigFile() (string, error) {
	dir, err := os.Getwd()
	if err != nil {
		return "", err
	}
	for {
		candidate := filepath.Join(dir, "opencrafters.yml")
		if _, err := os.Stat(candidate); err == nil {
			return candidate, nil
		}
		parent := filepath.Dir(dir)
		if parent == dir {
			break
		}
		dir = parent
	}
	return "", fmt.Errorf("opencrafters.yml not found in %s or any parent directory", dir)
}

func loadConfig(path string) (*ChallengeConfig, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var config ChallengeConfig
	if err := yaml.Unmarshal(data, &config); err != nil {
		return nil, err
	}
	if len(config.Steps) == 0 {
		return nil, fmt.Errorf("challenge defines no steps")
	}
	return &config, nil
}

func loadProgression(path string, config *ChallengeConfig) (*Progression, error) {
	data, err := os.ReadFile(path)
	if os.IsNotExist(err) {
		return defaultProgression(config), nil
	}
	if err != nil {
		return nil, err
	}
	var p Progression
	if err := yaml.Unmarshal(data, &p); err != nil {
		return nil, err
	}
	if p.Progress == nil {
		p.Progress = make(map[string]int)
	}
	return &p, nil
}

// defaultProgression builds a fresh progression for a challenge (all steps at 0,
// currentStep set to the first step).
func defaultProgression(config *ChallengeConfig) *Progression {
	progress := make(map[string]int, len(config.Steps))
	for _, step := range config.Steps {
		progress[step.ID] = 0
	}
	return &Progression{
		CurrentStep: config.Steps[0].ID,
		Progress:    progress,
	}
}

// syncProgress ensures every step in the config has an entry in the progress map
// and that currentStep points to a valid step.
func (s *AppState) syncProgress() {
	for _, step := range s.Config.Steps {
		if _, ok := s.Progression.Progress[step.ID]; !ok {
			s.Progression.Progress[step.ID] = 0
		}
	}
	if s.StepByID(s.Progression.CurrentStep) == nil {
		s.Progression.CurrentStep = s.Config.Steps[0].ID
	}
}
