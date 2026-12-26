package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestScanTreeGrepAndStats(t *testing.T) {
	dir := t.TempDir()
	if err := os.MkdirAll(filepath.Join(dir, ".git"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, ".git", "HEAD"), []byte("ref"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Join(dir, "src"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "src", "app.go"), []byte("package main\n// TODO: speed\n"), 0o644); err != nil {
		t.Fatal(err)
	}

	tree, err := scanTree(dir, 3, 50)
	if err != nil {
		t.Fatalf("scanTree failed: %v", err)
	}
	if tree.Count != 2 {
		t.Fatalf("expected 2 entries, got %d: %v", tree.Count, tree.Entries)
	}

	grep, err := fastGrep(dir, "todo", 10)
	if err != nil {
		t.Fatalf("fastGrep failed: %v", err)
	}
	if grep.Count != 1 || grep.Matches[0].Line != 2 {
		t.Fatalf("unexpected grep result: %+v", grep)
	}

	stats, err := repoStats(dir)
	if err != nil {
		t.Fatalf("repoStats failed: %v", err)
	}
	if stats.TotalFiles != 1 || stats.TotalLines != 2 {
		t.Fatalf("unexpected stats: %+v", stats)
	}
}

func TestValidationAndEmptyJSONArrays(t *testing.T) {
	emptyDir := t.TempDir()
	missingDir := filepath.Join(emptyDir, "missing")
	filePath := filepath.Join(emptyDir, "note.txt")
	if err := os.WriteFile(filePath, []byte("hello\n"), 0o644); err != nil {
		t.Fatal(err)
	}

	if _, err := scanTree(missingDir, 2, 10); err == nil {
		t.Fatal("expected error for missing scanTree root")
	}
	if _, err := fastGrep(missingDir, "hello", 10); err == nil {
		t.Fatal("expected error for missing fastGrep root")
	}
	if _, err := repoStats(missingDir); err == nil {
		t.Fatal("expected error for missing repoStats root")
	}
	if _, err := fastGrep(filePath, "hello", 10); err == nil {
		t.Fatal("expected error when fastGrep root is a file")
	}
	if _, err := repoStats(filePath); err == nil {
		t.Fatal("expected error when repoStats root is a file")
	}

	if _, err := scanTree(emptyDir, 0, 10); err == nil {
		t.Fatal("expected error for maxDepth=0")
	}
	if _, err := scanTree(emptyDir, 2, 0); err == nil {
		t.Fatal("expected error for maxEntries=0")
	}
	if _, err := fastGrep(emptyDir, "hello", 0); err == nil {
		t.Fatal("expected error for limit=0")
	}
	if _, err := fastGrep(emptyDir, "   ", 10); err == nil {
		t.Fatal("expected error for whitespace query")
	}

	blankDir := t.TempDir()
	tree, err := scanTree(blankDir, 2, 10)
	if err != nil {
		t.Fatalf("scanTree on empty dir failed: %v", err)
	}
	rawTree, err := json.Marshal(tree)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(rawTree), `"entries":[]`) {
		t.Fatalf("expected empty JSON array for entries, got: %s", rawTree)
	}

	grep, err := fastGrep(blankDir, "absent", 10)
	if err != nil {
		t.Fatalf("fastGrep on empty dir failed: %v", err)
	}
	rawGrep, err := json.Marshal(grep)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(rawGrep), `"matches":[]`) {
		t.Fatalf("expected empty JSON array for matches, got: %s", rawGrep)
	}
}

func TestSymlinkSkipVenvIgnoreUTF8AndTieBreak(t *testing.T) {
	outside := t.TempDir()
	secretPath := filepath.Join(outside, "secret.txt")
	if err := os.WriteFile(secretPath, []byte("OUTSIDE_SECRET_LINE\n"), 0o644); err != nil {
		t.Fatal(err)
	}

	root := t.TempDir()
	if err := os.Symlink(secretPath, filepath.Join(root, "escape.txt")); err != nil {
		t.Skipf("symlink unavailable: %v", err)
	}
	if err := os.MkdirAll(filepath.Join(root, "venv"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "venv", "ignored.py"), []byte("OUTSIDE_SECRET_LINE\n"), 0o644); err != nil {
		t.Fatal(err)
	}

	// Two extensions with identical line counts for deterministic tie-breaking.
	if err := os.WriteFile(filepath.Join(root, "a.go"), []byte("line1\nline2\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(root, "b.py"), []byte("line1\nline2\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	// Long multi-byte UTF-8 line to verify rune-safe truncation.
	longUnicode := "needle " + strings.Repeat("şğüöçı", 60) + "\n"
	if err := os.WriteFile(filepath.Join(root, "unicode.txt"), []byte(longUnicode), 0o644); err != nil {
		t.Fatal(err)
	}

	grepSecret, err := fastGrep(root, "OUTSIDE_SECRET_LINE", 10)
	if err != nil {
		t.Fatalf("fastGrep failed: %v", err)
	}
	if grepSecret.Count != 0 {
		t.Fatalf("expected symlink and venv files to be skipped, got %+v", grepSecret)
	}

	grepUnicode, err := fastGrep(root, "needle", 10)
	if err != nil {
		t.Fatalf("fastGrep unicode failed: %v", err)
	}
	if grepUnicode.Count != 1 {
		t.Fatalf("expected 1 unicode match, got %+v", grepUnicode)
	}
	if !utf8.ValidString(grepUnicode.Matches[0].Snippet) {
		t.Fatalf("snippet is not valid UTF-8: %q", grepUnicode.Matches[0].Snippet)
	}
	if len([]rune(grepUnicode.Matches[0].Snippet)) != 180 {
		t.Fatalf("expected 180 runes, got %d", len([]rune(grepUnicode.Matches[0].Snippet)))
	}

	stats, err := repoStats(root)
	if err != nil {
		t.Fatalf("repoStats failed: %v", err)
	}
	if stats.TotalFiles != 3 {
		t.Fatalf("expected 3 regular files (symlink & venv excluded), got %d", stats.TotalFiles)
	}
	if len(stats.ByExt) < 2 || stats.ByExt[0].Extension != ".go" || stats.ByExt[1].Extension != ".py" {
		t.Fatalf("expected deterministic .go before .py tie-break, got %+v", stats.ByExt)
	}
}
