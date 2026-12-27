package main

import (
	"bytes"
	"fmt"
	"io/fs"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"unicode/utf8"
)

type PackedFile struct {
	Path            string `json:"path"`
	Bytes           int    `json:"bytes"`
	EstimatedTokens int    `json:"estimated_tokens"`
	Truncated       bool   `json:"truncated"`
	Score           int    `json:"score,omitempty"`
}

type PackContextResult struct {
	Root            string       `json:"root"`
	TokenBudget     int          `json:"token_budget"`
	CharsPerToken   float64      `json:"chars_per_token"`
	EstimatedTokens int          `json:"estimated_tokens"`
	UtilizationPct  float64      `json:"utilization_pct"`
	FilesIncluded   int          `json:"files_included"`
	FilesOmitted    int          `json:"files_omitted"`
	Truncated       bool         `json:"truncated"`
	Files           []PackedFile `json:"files"`
	OmittedFiles    []string     `json:"omitted_files"`
	Bundle          string       `json:"bundle"`
}

type packCandidate struct {
	relPath string
	lang    string
	body    string
	score   int
}

func estimateTokens(text string, charsPerToken float64) int {
	if text == "" {
		return 0
	}
	runes := utf8.RuneCountInString(text)
	if runes == 0 {
		return 0
	}
	return int(math.Ceil(float64(runes) / charsPerToken))
}

func isLikelyBinary(data []byte) bool {
	sample := data
	if len(sample) > 8192 {
		sample = sample[:8192]
	}
	if bytes.IndexByte(sample, 0) >= 0 {
		return true
	}
	return !utf8.Valid(data)
}

func fenceLang(ext string) string {
	switch strings.ToLower(ext) {
	case ".go":
		return "go"
	case ".py":
		return "python"
	case ".js", ".mjs", ".cjs":
		return "javascript"
	case ".ts", ".tsx":
		return "typescript"
	case ".json", ".jsonl":
		return "json"
	case ".md":
		return "markdown"
	case ".sh":
		return "sh"
	case ".yaml", ".yml":
		return "yaml"
	case ".sql":
		return "sql"
	case ".html":
		return "html"
	case ".css":
		return "css"
	default:
		return ""
	}
}

func scoreCandidate(relPath, body string, terms []string) int {
	if len(terms) == 0 {
		return 0
	}
	lowerPath := strings.ToLower(relPath)
	lowerBody := strings.ToLower(body)
	score := 0
	for _, term := range terms {
		pathHits := strings.Count(lowerPath, term)
		bodyHits := strings.Count(lowerBody, term)
		score += pathHits*3 + bodyHits
	}
	return score
}

func packContext(
	root string,
	budget int,
	charsPerToken float64,
	extFilter string,
	query string,
	maxFileBytes int64,
) (PackContextResult, error) {
	if budget < 1 {
		return PackContextResult{}, fmt.Errorf("budget must be at least 1")
	}
	if math.IsNaN(charsPerToken) || math.IsInf(charsPerToken, 0) || charsPerToken <= 0 {
		return PackContextResult{}, fmt.Errorf("chars-per-token must be a positive finite number")
	}
	if maxFileBytes < 1 {
		return PackContextResult{}, fmt.Errorf("max-file-bytes must be at least 1")
	}
	absRoot, err := validateRootDir(root)
	if err != nil {
		return PackContextResult{}, err
	}

	allowedExt := parseExtFilter(extFilter)
	rawTerms := strings.Fields(strings.ToLower(strings.TrimSpace(query)))
	terms := make([]string, 0, len(rawTerms))
	for _, t := range rawTerms {
		if t != "" {
			terms = append(terms, t)
		}
	}

	candidates := make([]packCandidate, 0)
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
		ext := strings.ToLower(filepath.Ext(d.Name()))
		if allowedExt != nil && !allowedExt[ext] {
			return nil
		}
		info, infoErr := d.Info()
		if infoErr != nil || !info.Mode().IsRegular() || info.Size() > maxFileBytes {
			return nil
		}
		raw, readErr := os.ReadFile(path)
		if readErr != nil || isLikelyBinary(raw) {
			return nil
		}
		rel, relErr := filepath.Rel(absRoot, path)
		if relErr != nil {
			return nil
		}
		slashRel := filepath.ToSlash(rel)
		body := strings.TrimSpace(string(raw))
		candidates = append(candidates, packCandidate{
			relPath: slashRel,
			lang:    fenceLang(ext),
			body:    body,
			score:   scoreCandidate(slashRel, body, terms),
		})
		return nil
	})
	if err != nil {
		return PackContextResult{}, err
	}

	sort.Slice(candidates, func(i, j int) bool {
		if len(terms) > 0 && candidates[i].score != candidates[j].score {
			return candidates[i].score > candidates[j].score
		}
		return candidates[i].relPath < candidates[j].relPath
	})

	included := make([]PackedFile, 0)
	omitted := make([]string, 0)
	var bundleBuilder strings.Builder
	truncated := false
	budgetExhausted := false

	for _, cand := range candidates {
		if budgetExhausted {
			omitted = append(omitted, cand.relPath)
			truncated = true
			continue
		}

		prefix := ""
		if bundleBuilder.Len() > 0 {
			prefix = "\n"
		}
		header := fmt.Sprintf("### %s\n```%s\n", cand.relPath, cand.lang)
		footer := "\n```\n"
		block := header + cand.body + footer

		candidateBundle := bundleBuilder.String() + prefix + block
		if estimateTokens(candidateBundle, charsPerToken) <= budget {
			bundleBuilder.WriteString(prefix)
			bundleBuilder.WriteString(block)
			included = append(included, PackedFile{
				Path:            cand.relPath,
				Bytes:           len(cand.body),
				EstimatedTokens: estimateTokens(block, charsPerToken),
				Truncated:       false,
				Score:           cand.score,
			})
			continue
		}

		// Try to fit a rune-safe truncated snippet within remaining token budget.
		marker := "\n...[truncated]"
		currentRunes := utf8.RuneCountInString(bundleBuilder.String())
		overheadRunes := utf8.RuneCountInString(prefix + header + marker + footer)
		maxTotalRunes := int(math.Floor(float64(budget) * charsPerToken))
		availBodyRunes := maxTotalRunes - currentRunes - overheadRunes

		if availBodyRunes >= 24 && cand.body != "" {
			snippet := truncateRunes(cand.body, availBodyRunes)
			truncBlock := header + snippet + marker + footer
			// Shrink slightly if rounding pushed estimateTokens above budget.
			for len(snippet) > 0 && estimateTokens(bundleBuilder.String()+prefix+truncBlock, charsPerToken) > budget {
				runes := []rune(snippet)
				if len(runes) <= 8 {
					snippet = ""
					break
				}
				snippet = string(runes[:len(runes)-8])
				truncBlock = header + snippet + marker + footer
			}
			if snippet != "" && estimateTokens(bundleBuilder.String()+prefix+truncBlock, charsPerToken) <= budget {
				bundleBuilder.WriteString(prefix)
				bundleBuilder.WriteString(truncBlock)
				included = append(included, PackedFile{
					Path:            cand.relPath,
					Bytes:           len(snippet),
					EstimatedTokens: estimateTokens(truncBlock, charsPerToken),
					Truncated:       true,
					Score:           cand.score,
				})
				truncated = true
				budgetExhausted = true
				continue
			}
		}

		omitted = append(omitted, cand.relPath)
		truncated = true
	}

	bundle := bundleBuilder.String()
	estTokens := estimateTokens(bundle, charsPerToken)
	utilPct := math.Round((float64(estTokens)/float64(budget))*10000) / 100

	return PackContextResult{
		Root:            absRoot,
		TokenBudget:     budget,
		CharsPerToken:   charsPerToken,
		EstimatedTokens: estTokens,
		UtilizationPct:  utilPct,
		FilesIncluded:   len(included),
		FilesOmitted:    len(omitted),
		Truncated:       truncated,
		Files:           included,
		OmittedFiles:    omitted,
		Bundle:          bundle,
	}, nil
}
