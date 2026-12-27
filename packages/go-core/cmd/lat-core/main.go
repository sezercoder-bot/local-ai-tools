package main

import (
	"bufio"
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
	".git":          true,
	"node_modules":  true,
	"__pycache__":   true,
	".venv":         true,
	"venv":          true,
	"dist":          true,
	"build":         true,
	".pytest_cache": true,
}

type TreeResult struct {
	Root      string   `json:"root"`
	MaxDepth  int      `json:"max_depth"`
	Count     int      `json:"count"`
	Truncated bool     `json:"truncated"`
	Entries   []string `json:"entries"`
}

type GrepHit struct {
	File    string `json:"file"`
	Line    int    `json:"line"`
	Snippet string `json:"snippet"`
}

type GrepResult struct {
	Query     string    `json:"query"`
	Count     int       `json:"count"`
	Truncated bool      `json:"truncated"`
	Matches   []GrepHit `json:"matches"`
}

type ExtStat struct {
	Extension string `json:"extension"`
	Files     int    `json:"files"`
	Lines     int    `json:"lines"`
}

type StatsResult struct {
	Root       string    `json:"root"`
	TotalFiles int       `json:"total_files"`
	TotalLines int       `json:"total_lines"`
	ByExt      []ExtStat `json:"by_extension"`
}

func validateRootDir(root string) (string, error) {
	absRoot, err := filepath.Abs(root)
	if err != nil {
		return "", err
	}
	info, err := os.Stat(absRoot)
	if err != nil {
		return "", err
	}
	if !info.IsDir() {
		return "", fmt.Errorf("path is not a directory: %s", root)
	}
	return absRoot, nil
}

func truncateRunes(s string, maxRunes int) string {
	if maxRunes <= 0 {
		return ""
	}
	count := 0
	for i := range s {
		if count == maxRunes {
			return s[:i]
		}
		count++
	}
	return s
}

func scanTree(root string, maxDepth, maxEntries int) (TreeResult, error) {
	if maxDepth < 1 {
		return TreeResult{}, fmt.Errorf("max-depth must be at least 1")
	}
	if maxEntries < 1 {
		return TreeResult{}, fmt.Errorf("limit must be at least 1")
	}
	absRoot, err := validateRootDir(root)
	if err != nil {
		return TreeResult{}, err
	}

	entries := make([]string, 0)
	truncated := false
	err = filepath.WalkDir(absRoot, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil || path == absRoot {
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

func fastGrep(root, query string, limit int) (GrepResult, error) {
	if strings.TrimSpace(query) == "" {
		return GrepResult{}, fmt.Errorf("query must not be empty")
	}
	if limit < 1 {
		return GrepResult{}, fmt.Errorf("limit must be at least 1")
	}
	absRoot, err := validateRootDir(root)
	if err != nil {
		return GrepResult{}, err
	}
	needle := strings.ToLower(query)
	hits := make([]GrepHit, 0)
	truncated := false

	err = filepath.WalkDir(absRoot, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return nil
		}
		if d.Type()&os.ModeSymlink != 0 {
			return nil
		}
		if d.IsDir() {
			if ignoredDirs[d.Name()] {
				return filepath.SkipDir
			}
			return nil
		}
		info, err := d.Info()
		if err != nil || info.Size() > 2*1024*1024 {
			return nil
		}
		f, err := os.Open(path)
		if err != nil {
			return nil
		}
		defer f.Close()

		rel, _ := filepath.Rel(absRoot, path)
		scanner := bufio.NewScanner(f)
		scanner.Buffer(make([]byte, 0, 64*1024), 1024*1024)
		lineNo := 0
		for scanner.Scan() {
			lineNo++
			line := scanner.Text()
			if strings.Contains(strings.ToLower(line), needle) {
				if len(hits) >= limit {
					truncated = true
					return fs.SkipAll
				}
				snippet := truncateRunes(strings.TrimSpace(line), 180)
				hits = append(hits, GrepHit{
					File:    filepath.ToSlash(rel),
					Line:    lineNo,
					Snippet: snippet,
				})
			}
		}
		return nil
	})
	if err != nil {
		return GrepResult{}, err
	}
	return GrepResult{Query: query, Count: len(hits), Truncated: truncated, Matches: hits}, nil
}

func repoStats(root string) (StatsResult, error) {
	absRoot, err := validateRootDir(root)
	if err != nil {
		return StatsResult{}, err
	}
	counts := map[string]*ExtStat{}
	totalFiles := 0
	totalLines := 0

	err = filepath.WalkDir(absRoot, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return nil
		}
		if d.Type()&os.ModeSymlink != 0 {
			return nil
		}
		if d.IsDir() {
			if ignoredDirs[d.Name()] {
				return filepath.SkipDir
			}
			return nil
		}
		info, err := d.Info()
		if err != nil || info.Size() > 2*1024*1024 {
			return nil
		}
		ext := strings.ToLower(filepath.Ext(d.Name()))
		if ext == "" {
			ext = "(no-ext)"
		}
		f, err := os.Open(path)
		if err != nil {
			return nil
		}
		lines := 0
		scanner := bufio.NewScanner(f)
		scanner.Buffer(make([]byte, 0, 64*1024), 1024*1024)
		for scanner.Scan() {
			lines++
		}
		_ = f.Close()

		stat, ok := counts[ext]
		if !ok {
			stat = &ExtStat{Extension: ext}
			counts[ext] = stat
		}
		stat.Files++
		stat.Lines += lines
		totalFiles++
		totalLines += lines
		return nil
	})
	if err != nil {
		return StatsResult{}, err
	}

	byExt := make([]ExtStat, 0, len(counts))
	for _, s := range counts {
		byExt = append(byExt, *s)
	}
	sort.Slice(byExt, func(i, j int) bool {
		if byExt[i].Lines != byExt[j].Lines {
			return byExt[i].Lines > byExt[j].Lines
		}
		return byExt[i].Extension < byExt[j].Extension
	})
	return StatsResult{Root: absRoot, TotalFiles: totalFiles, TotalLines: totalLines, ByExt: byExt}, nil
}

func printJSON(v any) {
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	_ = enc.Encode(v)
}

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: lat-core <tree|grep|stats|hash-index|pack-context> [flags]")
		os.Exit(2)
	}
	switch os.Args[1] {
	case "tree":
		cmd := flag.NewFlagSet("tree", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to scan")
		maxDepth := cmd.Int("max-depth", 3, "maximum directory depth")
		limit := cmd.Int("limit", 100, "maximum entries to return")
		_ = cmd.Parse(os.Args[2:])
		if cmd.NArg() > 0 {
			fmt.Fprintf(os.Stderr, "unexpected arguments: %v\n", cmd.Args())
			os.Exit(2)
		}
		res, err := scanTree(*root, *maxDepth, *limit)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		printJSON(res)
	case "grep":
		cmd := flag.NewFlagSet("grep", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to search")
		query := cmd.String("query", "", "case-insensitive search text")
		limit := cmd.Int("limit", 30, "maximum matches to return")
		_ = cmd.Parse(os.Args[2:])
		if cmd.NArg() > 0 {
			fmt.Fprintf(os.Stderr, "unexpected arguments: %v\n", cmd.Args())
			os.Exit(2)
		}
		res, err := fastGrep(*root, *query, *limit)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		printJSON(res)
	case "stats":
		cmd := flag.NewFlagSet("stats", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to analyze")
		_ = cmd.Parse(os.Args[2:])
		if cmd.NArg() > 0 {
			fmt.Fprintf(os.Stderr, "unexpected arguments: %v\n", cmd.Args())
			os.Exit(2)
		}
		res, err := repoStats(*root)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		printJSON(res)
	case "hash-index":
		cmd := flag.NewFlagSet("hash-index", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to index")
		algo := cmd.String("algo", "sha256", "hash algorithm: sha256, sha1, or md5")
		workers := cmd.Int("workers", 0, "parallel hashing workers (0 = NumCPU)")
		maxSize := cmd.Int64("max-size", 10*1024*1024, "maximum file size in bytes to hash")
		limit := cmd.Int("limit", 5000, "maximum files to index")
		ext := cmd.String("ext", "", "optional comma-separated extension filter (e.g. .go,.py)")
		_ = cmd.Parse(os.Args[2:])
		if cmd.NArg() > 0 {
			fmt.Fprintf(os.Stderr, "unexpected arguments: %v\n", cmd.Args())
			os.Exit(2)
		}
		res, err := hashIndex(*root, *algo, *workers, *maxSize, *limit, *ext)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		printJSON(res)
	case "pack-context":
		cmd := flag.NewFlagSet("pack-context", flag.ExitOnError)
		root := cmd.String("root", ".", "root directory to pack")
		budget := cmd.Int("budget", 4096, "maximum estimated token budget")
		charsPerToken := cmd.Float64("chars-per-token", 3.8, "estimated characters per token")
		ext := cmd.String("ext", "", "optional comma-separated extension filter (e.g. .go,.py,.md)")
		query := cmd.String("query", "", "optional relevance query to prioritize matching files")
		maxFileBytes := cmd.Int64("max-file-bytes", 256*1024, "maximum single file size in bytes")
		_ = cmd.Parse(os.Args[2:])
		if cmd.NArg() > 0 {
			fmt.Fprintf(os.Stderr, "unexpected arguments: %v\n", cmd.Args())
			os.Exit(2)
		}
		res, err := packContext(*root, *budget, *charsPerToken, *ext, *query, *maxFileBytes)
		if err != nil {
			fmt.Fprintf(os.Stderr, "error: %v\n", err)
			os.Exit(1)
		}
		printJSON(res)
	default:
		fmt.Fprintf(os.Stderr, "unknown subcommand: %s\n", os.Args[1])
		os.Exit(2)
	}
}
