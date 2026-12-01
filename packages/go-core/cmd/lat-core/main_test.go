package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestScanTreeSkipsIgnoredDirs(t *testing.T) {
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
	if err := os.WriteFile(filepath.Join(dir, "src", "app.go"), []byte("package main"), 0o644); err != nil {
		t.Fatal(err)
	}

	res, err := scanTree(dir, 3, 50)
	if err != nil {
		t.Fatalf("scanTree failed: %v", err)
	}
	if res.Count != 2 {
		t.Fatalf("expected 2 entries (src/ and src/app.go), got %d: %v", res.Count, res.Entries)
	}
}
