package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

var ignoredDirs = map[string]bool{
	".git":         true,
	"node_modules": true,
	"__pycache__":  true,
	".venv":        true,
	"dist":         true,
	"build":        true,
}

type TreeResult struct {
	Root      string   `json:"root"`
	MaxDepth  int      `json:"max_depth"`
	Count     int      `json:"count"`
	Truncated bool     `json:"truncated"`
	Entries   []string `json:"entries"`
}

func scanTree(root string, maxDepth, maxEntries int) (TreeResult, error) {
	absRoot, err := filepath.Abs(root)
	if err != nil {
		return TreeResult{}, err
	}
	info, err := os.Stat(absRoot)
	if err != nil {
		return TreeResult{}, err
	}
	if !info.IsDir() {
		return TreeResult{}, fmt.Errorf("path is not a directory: %s", root)
	}

	var entries []string
	truncated := false
	err = filepath.WalkDir(absRoot, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return nil
		}
		if path == absRoot {
			return nil
		}
		rel, err := filepath.Rel(absRoot, path)
		if err != nil {
			return nil
		}
		if d.IsDir() && ignoredDirs[d.Name()] {
			return filepath.SkipDir
		}
		depth := strings.Count(rel, string(os.PathSeparator)) + 1
		if depth > maxDepth {
			if d.IsDir() {
				return filepath.SkipDir
			}
			return nil
		}
		if len(entries) >= maxEntries {
			truncated = true
			return fs.SkipAll
		}
		label := filepath.ToSlash(rel)
		if d.IsDir() {
			label += "/"
		}
		entries = append(entries, label)
		return nil
	})
	if err != nil {
		return TreeResult{}, err
	}
	sort.Strings(entries)
	return TreeResult{
		Root:      absRoot,
		MaxDepth:  maxDepth,
		Count:     len(entries),
		Truncated: truncated,
		Entries:   entries,
	}, nil
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: lat-core tree [--root .] [--max-depth 3] [--limit 100]")
		os.Exit(2)
	}
	switch os.Args[1] {
	case "tree":
		cmd := flag.NewFlagSet("tree", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to scan")
		maxDepth := cmd.Int("max-depth", 3, "maximum directory depth")
		limit := cmd.Int("limit", 100, "maximum entries to return")
		_ = cmd.Parse(os.Args[2:])
		res, err := scanTree(*root, *maxDepth, *limit)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		enc := json.NewEncoder(os.Stdout)
		enc.SetIndent("", "  ")
		_ = enc.Encode(res)
	default:
		fmt.Fprintf(os.Stderr, "unknown subcommand: %s\n", os.Args[1])
		os.Exit(2)
	}
}
