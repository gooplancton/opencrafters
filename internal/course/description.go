package course

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/cbroglie/mustache"
	"github.com/yuin/goldmark"
	"github.com/yuin/goldmark/extension"
	"github.com/yuin/goldmark/renderer/html"
)

var md = goldmark.New(
	goldmark.WithExtensions(extension.GFM),
	goldmark.WithRendererOptions(html.WithUnsafe()),
)

// MarkdownToHTML renders GitHub-flavoured markdown. Raw HTML (including the
// HTML comments course authors use to hide notes) is passed through.
func MarkdownToHTML(src string) string {
	var buf bytes.Buffer
	if err := md.Convert([]byte(src), &buf); err != nil {
		return "<pre>" + src + "</pre>"
	}
	return buf.String()
}

// untrustedMD drops raw HTML and javascript: links, unlike md.
var untrustedMD = goldmark.New(goldmark.WithExtensions(extension.GFM))

// UntrustedMarkdownToHTML renders markdown that no course author wrote, such
// as AI feedback. Raw HTML in it is left out.
func UntrustedMarkdownToHTML(src string) string {
	var buf bytes.Buffer
	if err := untrustedMD.Convert([]byte(src), &buf); err != nil {
		return ""
	}
	return buf.String()
}

// TemplateContext is the mustache context used for stage descriptions and
// starter templates.
func (c *Course) TemplateContext(lang string) map[string]any {
	l := LookupLanguage(lang)
	ctx := map[string]any{
		"course_name":            c.Name,
		"course_slug":            c.Slug,
		"language_name":          l.Name,
		"language_slug":          l.Slug,
		"buildpack_with_version": c.LatestBuildpack(lang),
		"reader_is_bot":          false,
	}
	if lang != "" {
		ctx["language_is_"+lang] = true
		ctx["lang_is_"+lang] = true
	}
	return ctx
}

// DescriptionPath finds stage_descriptions/*-<slug>.md for the stage.
func (c *Course) DescriptionPath(stage *Stage) (string, error) {
	dir := filepath.Join(c.Dir, "stage_descriptions")
	matches, _ := filepath.Glob(filepath.Join(dir, "*-"+stage.Slug+".md"))
	if len(matches) == 0 {
		return "", fmt.Errorf("no description found for stage %s in %s", stage.Slug, dir)
	}
	return matches[0], nil
}

// DescriptionMarkdown returns the stage instructions rendered for the language.
func (c *Course) DescriptionMarkdown(stage *Stage, lang string) (string, error) {
	path, err := c.DescriptionPath(stage)
	if err != nil {
		return "", err
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return RenderTemplate(string(raw), c.TemplateContext(lang))
}

// RenderTemplate renders a mustache template without HTML escaping.
func RenderTemplate(src string, ctx map[string]any) (string, error) {
	tmpl, err := mustache.ParseStringRaw(src, true)
	if err != nil {
		return "", err
	}
	out, err := tmpl.Render(ctx)
	if err != nil {
		return "", err
	}
	return strings.TrimSpace(out) + "\n", nil
}
