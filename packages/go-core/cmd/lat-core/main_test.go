package main

import (
	"os"
	"path/filepath"
	"testing"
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
