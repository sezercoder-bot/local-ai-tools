package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"unicode/utf8"
)

func TestHashIndexParallelDeterminismFiltersAndSafety(t *testing.T) {
	outside := t.TempDir()
	secret := filepath.Join(outside, "secret.txt")
	if err := os.WriteFile(secret, []byte("outside-secret"), 0o644); err != nil {
		t.Fatal(err)
	}

	root := t.TempDir()
	if err := os.MkdirAll(filepath.Join(root, "sub"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(root, ".git"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, ".git", "HEAD"), []byte("ignored"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(secret, filepath.Join(root, "escape.txt")); err != nil {
		t.Skipf("symlink unavailable: %v", err)
	}

	files := map[string]string{
		"a.go":       "package main\n",
		"b.py":       "print('hello')\n",
		"sub/c.md":   "# Notes\n",
		"sub/big.go": strings.Repeat("x", 4096),
	}
	for rel, body := range files {
		if err := os.WriteFile(filepath.Join(root, rel), []byte(body), 0o644); err != nil {
			t.Fatal(err)
		}
	}

	// Deterministic across different worker counts (1 vs 8).
	res1, err := hashIndex(root, "sha256", 1, 1024*1024, 100, "")
	if err != nil {
		t.Fatalf("hashIndex(workers=1) failed: %v", err)
	}
	res8, err := hashIndex(root, "sha256", 8, 1024*1024, 100, "")
	if err != nil {
		t.Fatalf("hashIndex(workers=8) failed: %v", err)
	}
	if res1.TotalFiles != 4 || res8.TotalFiles != 4 {
		t.Fatalf("expected 4 files (skipping .git & symlink), got %d and %d", res1.TotalFiles, res8.TotalFiles)
	}
	if res1.TreeHash != res8.TreeHash || len(res1.TreeHash) != 64 {
		t.Fatalf("tree hash mismatch across workers: %s vs %s", res1.TreeHash, res8.TreeHash)
	}

	// Verify exact SHA-256 digest of a.go.
	expectedSum := sha256.Sum256([]byte("package main\n"))
	expectedHex := hex.EncodeToString(expectedSum[:])
	if res1.Files[0].Path != "a.go" || res1.Files[0].Hash != expectedHex {
		t.Fatalf("unexpected first file entry: %+v (expected %s)", res1.Files[0], expectedHex)
	}

	// Verify maxSize skipping, extension filtering, and md5/sha1 support.
	smallOnly, err := hashIndex(root, "md5", 4, 100, 100, ".go,.py")
	if err != nil {
		t.Fatalf("hashIndex filtered failed: %v", err)
	}
	if smallOnly.TotalFiles != 2 || smallOnly.SkippedLarge != 1 || len(smallOnly.Files[0].Hash) != 32 {
		t.Fatalf("unexpected filtered md5 result: %+v", smallOnly)
	}

	sha1Res, err := hashIndex(root, "sha1", 2, 1024*1024, 2, "")
	if err != nil {
		t.Fatalf("hashIndex sha1 limited failed: %v", err)
	}
	if sha1Res.TotalFiles != 2 || !sha1Res.Truncated || len(sha1Res.Files[0].Hash) != 40 {
		t.Fatalf("unexpected limited sha1 result: %+v", sha1Res)
	}
}

func TestHashIndexValidationAndEmptyArray(t *testing.T) {
	emptyDir := t.TempDir()
	res, err := hashIndex(emptyDir, "sha256", 0, 1024, 100, "")
	if err != nil {
		t.Fatalf("hashIndex on empty dir failed: %v", err)
	}
	raw, err := json.Marshal(res)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(raw), `"files":[]`) {
		t.Fatalf("expected empty JSON array for files, got %s", raw)
	}

	if _, err := hashIndex(emptyDir, "blake2", 2, 1024, 100, ""); err == nil {
		t.Fatal("expected error for unsupported algorithm")
	}
	if _, err := hashIndex(emptyDir, "sha256", -1, 1024, 100, ""); err == nil {
		t.Fatal("expected error for negative workers")
	}
	if _, err := hashIndex(emptyDir, "sha256", 2, 0, 100, ""); err == nil {
		t.Fatal("expected error for maxSize=0")
	}
	if _, err := hashIndex(emptyDir, "sha256", 2, 1024, 0, ""); err == nil {
		t.Fatal("expected error for limit=0")
	}
	if _, err := hashIndex(filepath.Join(emptyDir, "missing"), "sha256", 2, 1024, 100, ""); err == nil {
		t.Fatal("expected error for missing root")
	}
}

func TestPackContextBudgetQueryPrioritizationAndSafety(t *testing.T) {
	outside := t.TempDir()
	secret := filepath.Join(outside, "secret.txt")
	if err := os.WriteFile(secret, []byte("TOP_SECRET_OUTSIDE"), 0o644); err != nil {
		t.Fatal(err)
	}

	root := t.TempDir()
	if err := os.Symlink(secret, filepath.Join(root, "link.txt")); err != nil {
		t.Skipf("symlink unavailable: %v", err)
	}
	// Binary file must be skipped cleanly.
	if err := os.WriteFile(filepath.Join(root, "bin.dat"), []byte{0x00, 0x01, 0x02, 0xff}, 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "alpha.py"), []byte("def helper():\n    return 1\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "zeta_mcp.go"), []byte("package main\n// MCP server telemetry handler\nfunc mcpTelemetry() {}\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "unicode.md"), []byte("# Türkçe Başlık\n"+strings.Repeat("şğüöçı ", 80)), 0o644); err != nil {
		t.Fatal(err)
	}

	// Query prioritization should place zeta_mcp.go first even though alpha.py is alphabetically earlier.
	prioritized, err := packContext(root, 4096, 3.8, "", "mcp telemetry", 65536)
	if err != nil {
		t.Fatalf("packContext prioritized failed: %v", err)
	}
	if prioritized.FilesIncluded != 3 {
		t.Fatalf("expected 3 text files (skipping binary & symlink), got %d: %+v", prioritized.FilesIncluded, prioritized.Files)
	}
	if prioritized.Files[0].Path != "zeta_mcp.go" {
		t.Fatalf("expected zeta_mcp.go ranked first, got %s", prioritized.Files[0].Path)
	}
	if strings.Contains(prioritized.Bundle, "TOP_SECRET_OUTSIDE") {
		t.Fatal("symlink content leaked into context bundle")
	}

	// Tight budget must enforce EstimatedTokens <= TokenBudget and keep UTF-8 valid.
	tight, err := packContext(root, 60, 3.8, "", "", 65536)
	if err != nil {
		t.Fatalf("packContext tight budget failed: %v", err)
	}
	if tight.EstimatedTokens > tight.TokenBudget {
		t.Fatalf("budget exceeded: estimated=%d > budget=%d", tight.EstimatedTokens, tight.TokenBudget)
	}
	if !tight.Truncated || tight.FilesOmitted == 0 {
		t.Fatalf("expected truncation and omitted files under tight budget, got %+v", tight)
	}
	if !utf8.ValidString(tight.Bundle) {
		t.Fatal("packed bundle contains invalid UTF-8")
	}

	// Extension filter (.py only).
	pyOnly, err := packContext(root, 1024, 3.8, "py", "", 65536)
	if err != nil {
		t.Fatalf("packContext ext filter failed: %v", err)
	}
	if pyOnly.FilesIncluded != 1 || pyOnly.Files[0].Path != "alpha.py" {
		t.Fatalf("expected only alpha.py, got %+v", pyOnly.Files)
	}
}

func TestPackContextValidationEmptyAndConcurrentRace(t *testing.T) {
	emptyDir := t.TempDir()
	empty, err := packContext(emptyDir, 1024, 3.8, "", "", 65536)
	if err != nil {
		t.Fatalf("packContext on empty dir failed: %v", err)
	}
	raw, err := json.Marshal(empty)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(raw), `"files":[]`) || !strings.Contains(string(raw), `"omitted_files":[]`) {
		t.Fatalf("expected empty JSON arrays, got %s", raw)
	}

	if _, err := packContext(emptyDir, 0, 3.8, "", "", 65536); err == nil {
		t.Fatal("expected error for budget=0")
	}
	if _, err := packContext(emptyDir, 100, 0, "", "", 65536); err == nil {
		t.Fatal("expected error for charsPerToken=0")
	}
	if _, err := packContext(emptyDir, 100, math.NaN(), "", "", 65536); err == nil {
		t.Fatal("expected error for NaN charsPerToken")
	}
	if _, err := packContext(emptyDir, 100, 3.8, "", "", 0); err == nil {
		t.Fatal("expected error for maxFileBytes=0")
	}

	// Concurrent stress test under `go test -race`.
	workDir := t.TempDir()
	for i := 0; i < 12; i++ {
		name := filepath.Join(workDir, strings.Repeat("f", i+1)+".txt")
		if err := os.WriteFile(name, []byte("concurrent test payload\n"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	var wg sync.WaitGroup
	for i := 0; i < 4; i++ {
		wg.Add(2)
		go func() {
			defer wg.Done()
			if _, e := hashIndex(workDir, "sha256", 4, 1024*1024, 100, ""); e != nil {
				t.Errorf("concurrent hashIndex failed: %v", e)
			}
		}()
		go func() {
			defer wg.Done()
			if _, e := packContext(workDir, 512, 3.8, ".txt", "payload", 65536); e != nil {
				t.Errorf("concurrent packContext failed: %v", e)
			}
		}()
	}
	wg.Wait()
}
