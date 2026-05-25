package state

// Language defines how to build and run a solution for a specific language.
type Language struct {
	Build      string `yaml:"build"`
	Executable string `yaml:"executable"`
}

// Step represents a single challenge step.
type Step struct {
	ID          string   `yaml:"id"`
	Name        string   `yaml:"name"`
	Description string   `yaml:"description"`
	Difficulty  int      `yaml:"difficulty"`
	Hints       []string `yaml:"hints"`
	Test        string   `yaml:"test"`
}

// ChallengeConfig holds the full contents of opencrafters.yml.
type ChallengeConfig struct {
	Name        string              `yaml:"name"`
	Description string              `yaml:"description"`
	Author      string              `yaml:"author"`
	Progression string              `yaml:"progression"`
	Languages   map[string]Language `yaml:"languages"`
	Steps       []Step              `yaml:"steps"`
}

// Progression tracks the user's state through the challenge.
type Progression struct {
	PreferredLanguage string         `yaml:"preferredLanguage"`
	CurrentStep       string         `yaml:"currentStep"`
	Progress          map[string]int `yaml:"progress"`
}

// AppState combines the challenge config and user progression into a single runtime state.
type AppState struct {
	Config          *ChallengeConfig
	Progression     *Progression
	ChallengeDir    string
	ConfigPath      string
	ProgressionPath string
}
