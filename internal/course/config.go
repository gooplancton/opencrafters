package course

import (
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

// ConfigFile holds OpenCrafters-specific settings that have no place in
// course-definition.yml (whose schema course-sdk validates strictly).
const ConfigFile = "opencrafters.yml"

const (
	RunnerNative = "native" // run compile.sh and the tester directly on this machine
	RunnerDocker = "docker" // run them in a container built from dockerfiles/
)

// Config is the content of opencrafters.yml. Every field is optional.
//
//	runner: docker
//	docker:
//	  capabilities: [SYS_NICE, IPC_LOCK]
//	native:
//	  requires: [python3, gcc]
//	  languages:
//	    rust: [cargo >= 1.84]
type Config struct {
	Runner string        `yaml:"runner"`
	Docker DockerConfig  `yaml:"docker"`
	Native *NativeConfig `yaml:"native"`
}

// NativeConfig says that a Docker course also runs directly on Linux, and which
// commands that takes. An entry can ask for a version: "verilator >= 5".
type NativeConfig struct {
	Requires  []string            `yaml:"requires"`  // for every language
	Languages map[string][]string `yaml:"languages"` // in addition, by language slug
}

type DockerConfig struct {
	// Linux capabilities added to the test container, from AllowedCapabilities.
	Capabilities []string `yaml:"capabilities"`
}

// AllowedCapabilities are the capabilities a course may request. Anything that
// would let a test escape the container (SYS_ADMIN, privileged mode, host
// mounts, ...) is deliberately not configurable.
var AllowedCapabilities = map[string]string{
	"SYS_NICE":     "real-time scheduling and CPU affinity",
	"IPC_LOCK":     "locking memory (mlock/mlockall) and huge pages",
	"SYS_RESOURCE": "raising resource limits",
	"NET_ADMIN":    "socket options such as SO_BUSY_POLL above the default",
}

func loadConfig(dir string) (Config, error) {
	var cfg Config
	raw, err := os.ReadFile(filepath.Join(dir, ConfigFile))
	if os.IsNotExist(err) {
		return cfg, nil
	}
	if err != nil {
		return cfg, err
	}
	if err := yaml.Unmarshal(raw, &cfg); err != nil {
		return cfg, fmt.Errorf("invalid %s: %w", ConfigFile, err)
	}
	switch cfg.Runner {
	case "", RunnerNative, RunnerDocker:
	default:
		return cfg, fmt.Errorf("%s: runner must be %q or %q, not %q", ConfigFile, RunnerNative, RunnerDocker, cfg.Runner)
	}
	if cfg.Native != nil {
		lists := [][]string{cfg.Native.Requires}
		for _, list := range cfg.Native.Languages {
			lists = append(lists, list)
		}
		for _, list := range lists {
			for _, req := range list {
				if !requirement.MatchString(req) {
					return cfg, fmt.Errorf("%s: %q should be a command, or a command with a version like \"gcc >= 9\"", ConfigFile, req)
				}
			}
		}
	}
	for i, c := range cfg.Docker.Capabilities {
		c = strings.ToUpper(strings.TrimPrefix(strings.ToUpper(c), "CAP_"))
		if _, ok := AllowedCapabilities[c]; !ok {
			allowed := make([]string, 0, len(AllowedCapabilities))
			for k := range AllowedCapabilities {
				allowed = append(allowed, k)
			}
			sort.Strings(allowed)
			return cfg, fmt.Errorf("%s: capability %q is not allowed (allowed: %s)", ConfigFile, c, strings.Join(allowed, ", "))
		}
		cfg.Docker.Capabilities[i] = c
	}
	return cfg, nil
}

// Runner is the runner that tests in this language use: $OPENCRAFTERS_RUNNER
// if set, else the course's choice, else native. On Linux, a Docker course with
// a `native` section runs natively if everything it needs is installed. If not,
// missing says what to install to get by without Docker.
func (c *Course) Runner(lang string) (runner string, missing []string) {
	if r := os.Getenv("OPENCRAFTERS_RUNNER"); r == RunnerNative || r == RunnerDocker {
		return r, nil
	}
	if c.Config.Runner != RunnerDocker {
		return RunnerNative, nil
	}
	if runtime.GOOS != "linux" || c.Config.Native == nil {
		return RunnerDocker, nil
	}
	for _, list := range [][]string{c.Config.Native.Requires, c.Config.Native.Languages[lang]} {
		for _, req := range list {
			if !installed(req) {
				missing = append(missing, req)
			}
		}
	}
	if len(missing) > 0 {
		return RunnerDocker, missing
	}
	return RunnerNative, nil
}

// DockerfilePath is the newest dockerfiles/<buildpack>-<version>.Dockerfile for lang.
func (c *Course) DockerfilePath(lang string) (string, error) {
	bp := c.LatestBuildpack(lang)
	if bp == "" {
		return "", fmt.Errorf("%s has no dockerfiles/%s-<version>.Dockerfile, which the Docker runner needs", c.Name, Buildpack(lang))
	}
	return filepath.Join(c.Dir, "dockerfiles", bp+".Dockerfile"), nil
}
