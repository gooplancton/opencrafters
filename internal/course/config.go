package course

import (
	"fmt"
	"os"
	"path/filepath"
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
type Config struct {
	Runner string       `yaml:"runner"`
	Docker DockerConfig `yaml:"docker"`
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

// Runner is the runner tests use: $OPENCRAFTERS_RUNNER if set (to run a
// Docker course natively on Linux, or force Docker for any course), else the
// course's choice, else native.
func (c *Course) Runner() string {
	if r := os.Getenv("OPENCRAFTERS_RUNNER"); r == RunnerNative || r == RunnerDocker {
		return r
	}
	if c.Config.Runner != "" {
		return c.Config.Runner
	}
	return RunnerNative
}

// DockerfilePath is the newest dockerfiles/<buildpack>-<version>.Dockerfile for lang.
func (c *Course) DockerfilePath(lang string) (string, error) {
	bp := c.LatestBuildpack(lang)
	if bp == "" {
		return "", fmt.Errorf("%s has no dockerfiles/%s-<version>.Dockerfile, which the Docker runner needs", c.Name, Buildpack(lang))
	}
	return filepath.Join(c.Dir, "dockerfiles", bp+".Dockerfile"), nil
}
