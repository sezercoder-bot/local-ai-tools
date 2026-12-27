package main

import (
	"crypto/md5"
	"crypto/sha1"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"hash"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"
	"time"
)

type HashEntry struct {
	Path      string `json:"path"`
	SizeBytes int64  `json:"size_bytes"`
	Hash      string `json:"hash"`
	ModTime   string `json:"mod_time"`
}

type HashIndexResult struct {
	Root         string      `json:"root"`
	Algorithm    string      `json:"algorithm"`
	Workers      int         `json:"workers"`
	TotalFiles   int         `json:"total_files"`
	TotalBytes   int64       `json:"total_bytes"`
	SkippedLarge int         `json:"skipped_large"`
	Truncated    bool        `json:"truncated"`
	TreeHash     string      `json:"tree_hash"`
	Files        []HashEntry `json:"files"`
}

type hashJob struct {
	idx     int
	absPath string
	relPath string
	size    int64
	modTime time.Time
}

type hashOutcome struct {
	entry HashEntry
	ok    bool
}

func newHasher(algo string) (hash.Hash, error) {
	switch algo {
	case "sha256":
		return sha256.New(), nil
	case "sha1":
		return sha1.New(), nil
	case "md5":
		return md5.New(), nil
	default:
		return nil, fmt.Errorf("unsupported algorithm %q (use sha256, sha1, or md5)", algo)
	}
}

func parseExtFilter(raw string) map[string]bool {
	trimmed := strings.TrimSpace(raw)
	if trimmed == "" {
		return nil
	}
	allowed := map[string]bool{}
	for _, part := range strings.Split(trimmed, ",") {
		ext := strings.ToLower(strings.TrimSpace(part))
		if ext == "" {
			continue
		}
		if !strings.HasPrefix(ext, ".") {
			ext = "." + ext
		}
		allowed[ext] = true
	}
	if len(allowed) == 0 {
		return nil
	}
	return allowed
}

func hashFileContents(absPath, algo string) (string, error) {
	h, err := newHasher(algo)
	if err != nil {
		return "", err
	}
	f, err := os.Open(absPath)
	if err != nil {
		return "", err
	}
	defer f.Close()
	if _, err := io.Copy(h, f); err != nil {
		return "", err
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

func hashIndex(root, algo string, workers int, maxSize int64, limit int, extFilter string) (HashIndexResult, error) {
	normAlgo := strings.ToLower(strings.TrimSpace(algo))
	if normAlgo == "" {
		normAlgo = "sha256"
	}
	if _, err := newHasher(normAlgo); err != nil {
		return HashIndexResult{}, err
	}
	if workers == 0 {
		workers = runtime.NumCPU()
		if workers < 1 {
			workers = 1
		}
	}
	if workers < 1 || workers > 256 {
		return HashIndexResult{}, fmt.Errorf("workers must be between 1 and 256")
	}
	if maxSize < 1 {
		return HashIndexResult{}, fmt.Errorf("max-size must be at least 1")
	}
	if limit < 1 {
		return HashIndexResult{}, fmt.Errorf("limit must be at least 1")
	}
	absRoot, err := validateRootDir(root)
	if err != nil {
		return HashIndexResult{}, err
	}

	allowedExt := parseExtFilter(extFilter)
	candidates := make([]hashJob, 0)
	skippedLarge := 0
	truncated := false

	err = filepath.WalkDir(absRoot, func(path string, d fs.DirEntry, walkErr error) error {
		if walkErr != nil {
			return nil
		}
		if d.Type()&os.ModeSymlink != 0 {
			return nil
		}
		if d.IsDir() {
			if path != absRoot && ignoredDirs[d.Name()] {
				return filepath.SkipDir
			}
			return nil
		}
		if allowedExt != nil {
			ext := strings.ToLower(filepath.Ext(d.Name()))
			if !allowedExt[ext] {
				return nil
			}
		}
		info, infoErr := d.Info()
		if infoErr != nil || !info.Mode().IsRegular() {
			return nil
		}
		if info.Size() > maxSize {
			skippedLarge++
			return nil
		}
		if len(candidates) >= limit {
			truncated = true
			return fs.SkipAll
		}
		rel, relErr := filepath.Rel(absRoot, path)
		if relErr != nil {
			return nil
		}
		candidates = append(candidates, hashJob{
			idx:     len(candidates),
			absPath: path,
			relPath: filepath.ToSlash(rel),
			size:    info.Size(),
			modTime: info.ModTime().UTC(),
		})
		return nil
	})
	if err != nil {
		return HashIndexResult{}, err
	}

	outcomes := make([]hashOutcome, len(candidates))
	if len(candidates) > 0 {
		workerCount := workers
		if workerCount > len(candidates) {
			workerCount = len(candidates)
		}
		jobCh := make(chan hashJob)
		var wg sync.WaitGroup
		wg.Add(workerCount)
		for i := 0; i < workerCount; i++ {
			go func() {
				defer wg.Done()
				for job := range jobCh {
					digest, hashErr := hashFileContents(job.absPath, normAlgo)
					if hashErr != nil {
						continue
					}
					outcomes[job.idx] = hashOutcome{
						ok: true,
						entry: HashEntry{
							Path:      job.relPath,
							SizeBytes: job.size,
							Hash:      digest,
							ModTime:   job.modTime.Format(time.RFC3339),
						},
					}
				}
			}()
		}
		for _, job := range candidates {
			jobCh <- job
		}
		close(jobCh)
		wg.Wait()
	}

	entries := make([]HashEntry, 0, len(candidates))
	var totalBytes int64
	for _, out := range outcomes {
		if out.ok {
			entries = append(entries, out.entry)
			totalBytes += out.entry.SizeBytes
		}
	}
	sort.Slice(entries, func(i, j int) bool {
		return entries[i].Path < entries[j].Path
	})

	treeHasher, _ := newHasher(normAlgo)
	for _, entry := range entries {
		_, _ = fmt.Fprintf(treeHasher, "%s:%s\n", entry.Path, entry.Hash)
	}
	treeHash := hex.EncodeToString(treeHasher.Sum(nil))

	return HashIndexResult{
		Root:         absRoot,
		Algorithm:    normAlgo,
		Workers:      workers,
		TotalFiles:   len(entries),
		TotalBytes:   totalBytes,
		SkippedLarge: skippedLarge,
		Truncated:    truncated,
		TreeHash:     treeHash,
		Files:        entries,
	}, nil
}
