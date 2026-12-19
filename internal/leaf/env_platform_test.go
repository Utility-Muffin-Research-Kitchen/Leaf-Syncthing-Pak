package leaf

import "testing"

func TestLoadEnvironmentPlatforms(t *testing.T) {
	load := func(platform string) (Environment, error) {
		return loadEnvironment(func(name string) (string, bool) {
			if name == "PLATFORM" {
				return platform, true
			}
			return "", false
		})
	}
	for _, platform := range []string{"mlp1", "rgdsplus"} {
		env, err := load(platform)
		if err != nil {
			t.Fatalf("%s: %v", platform, err)
		}
		if env.Platform != platform {
			t.Fatalf("platform = %q, want %q", env.Platform, platform)
		}
	}
	// A package id is not a board: Leaf exports the board's name.
	for _, platform := range []string{"mlp1-xylem", "tg5040"} {
		if _, err := load(platform); err == nil {
			t.Fatalf("%s: accepted", platform)
		}
	}
}
