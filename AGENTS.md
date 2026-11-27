# AGENTS.md — AI Onboarding & Project Operations Manual

Welcome to the **Loumizou Static Portfolio Website** repository. This document is the single source of truth for AI agents, developers, and collaborators working on this project.

---

## 1. Executive Summary & Project Purpose

* **Client / Brand**: Zouhayer Gharbi (`Loumizou`) — Freelance Illustrator, Concept Artist & Character Designer.
* **Live Website**: [https://loumizhu.github.io/loumizou/](https://loumizhu.github.io/loumizou/) (Custom Domain: `loumizou.com`).
* **Repository**: `https://github.com/loumizhu/loumizou.git` (Branch: `main`).
* **Design Philosophy**: Retro-futuristic pixel arcade aesthetic, deep space atmosphere (`#011423`), animated starfields/nebula banners, paired with high-definition digital illustrations and storyboards.

---

## 2. Architecture & File Structure

This repository is a lightweight, zero-build static site. HTML files are served directly by GitHub Pages.

```
Loumizou.Com-Static-Site/
├── index.html                   # Homepage: Featured & Main Illustrations Gallery
├── characters/
│   └── index.html               # Character Design portfolio gallery
├── environments/
│   └── index.html               # Environment & Background art gallery
├── storyboard/
│   └── index.html               # Storyboard & Sequential art gallery
├── about/
│   ├── index.html               # Official Contact & About page (Commissions / Bio)
│   └── test-pixel-operator.html # Interactive Font & Layout Test Lab (Pixel Operator)
├── test-pixel-operator.html     # Root shortcut for font & layout test lab
├── fonts/
│   └── pixel-operator/          # Self-hosted Pixel Operator font family (WOFF2 & TTF)
│       ├── PixelOperator.woff2 / .ttf       (Regular 16px)
│       ├── PixelOperator-Bold.woff2 / .ttf  (Bold 16px)
│       ├── PixelOperator8.woff2 / .ttf      (Chunky 8px Arcade)
│       ├── PixelOperatorMono.woff2 / .ttf   (Monospace 8-bit)
│       └── PixelOperatorSC.woff2 / .ttf     (Small Caps)
├── css/
│   ├── pixel-operator.css       # @font-face rules for Pixel Operator variants
│   ├── lz-gallery.css           # Modern CSS Grid, Lightbox & Card styling
│   ├── style.min.css / style.css# Base theme styling
│   └── responsive.min.css       # Mobile responsiveness rules
├── js/
│   ├── front.bundle.js          # Front UI interactions & animations
│   ├── maxmegamenu.js           # Header navigation menu
│   └── photoswipe.bundle.js     # Lightbox gallery viewer
├── images/                      # Portfolio gallery artwork (WebP format)
├── img/                         # Logos, starfield backgrounds, nebula banners, icons
├── gallery-data.json            # Master artwork metadata database (Titles, Tags, Descriptions)
├── update-galleries.py          # Automation: scans images/ and rebuilds gallery HTML + JSON-LD
├── update-galleries.exe         # Compiled Windows executable for update-galleries.py
├── embed-gallery-metadata.py    # SEO & Structured data generator
├── sitemap.xml & robots.txt     # Search engine indexation configurations
└── AGENTS.md                    # This onboarding document
```

---

## 3. Core Systems & Workflows

### A. Gallery Management Automation
* **Artwork Metadata Source**: `gallery-data.json` contains metadata (title, alt text, description, craft/tools, project, tags) keyed by relative image path (e.g., `"characters/images/50_Desert-princess.webp"`).
* **Sync Script**: Whenever new images are added, removed, or renamed in `images/`:
  ```bash
  python update-galleries.py
  # or run update-galleries.exe
  ```
  This automatically regenerates gallery HTML markup, PhotoSwipe captions, and Schema.org `ImageGallery` JSON-LD structured data.

### B. Typography & Font System
* **Primary Pixel Font**: `Pixel Operator` (Open-source CC0 font by Jayvee Enaguas / HarvettFox96).
  * Served locally in WOFF2 (ultralight, ~4.5KB per weight) with TTF fallback.
  * Stylesheet: `css/pixel-operator.css`.
  * Variants available: Regular, Bold, Pixel Operator 8 (arcade), Mono, Small Caps.
* **Legacy Font**: `VT323` (Google Fonts fallback).
* **Clean Reading Rule**: Avoid blurry text shadows when using small pixel fonts. Use crisp contrast (no text shadow) or 1-2px solid retro drop shadow (`2px 2px 0 #0d1e3d`).

### C. Unified Page & Footer Layout Standards
* **Page Header**:
  * Logo linked to `index.html`.
  * Horizontal menu: `Illustrations`, `Characters`, `Environments`, `Storyboards`, `Contact`.
* **Content Container**:
  * Centered unified column (`max-width: 820px`).
  * Page title at top (`<h1>Get in Touch</h1>`), followed by narrative pitch, structured capability list, and prominent contact call-to-action.
* **Unified Footer Pattern**:
  * Single cohesive horizontal bar (never split across multiple disconnected rows).
  * Structure:
    ```html
    <footer class="unified-site-footer">
      <div class="unified-footer-inner">
        <nav class="unified-footer-menu" aria-label="Page navigation">
          <a href="../index.html">Illustrations</a>
          <a href="../characters/index.html">Characters</a>
          <a href="../environments/index.html">Environments</a>
          <a href="../storyboard/index.html">Storyboards</a>
          <a href="../about/index.html" class="is-current">Contact</a>
        </nav>
        <span class="unified-footer-separator">|</span>
        <div class="unified-footer-rights">
          &copy; all rights reserved &mdash; <a href="mailto:zou.gharbi@gmail.com">zou.gharbi@gmail.com</a>
        </div>
      </div>
    </footer>
    ```

---

## 4. Brand Guidelines for AI Agents

* **Artist Name**: Zouhayer Gharbi (Pseudonym: *Loumizou*).
* **Primary Business Email**: `zou.gharbi@gmail.com` (Official business & commissions).
* **Key Creative Services**:
  1. Character Design & Turnarounds (2D animation, game concept).
  2. Environment Concept Art & Matte Backgrounds.
  3. Storyboards & Visual Development.
  4. Book Covers & Commercial Key Art.
* **Tone of Voice**: Professional, passionate about academic draftsmanship and visual storytelling, client-focused, reliable.

---

## 5. Decision Rules for Future Changes

1. **Before deleting or overwriting gallery images**: Always check `gallery-data.json` to preserve existing SEO titles and tags.
2. **When modifying HTML**: Keep inline schema and OpenGraph metadata intact.
3. **Commit convention**: Use clear, concise commit messages (e.g., `feat(font): add Pixel Operator webfonts`, `refactor(layout): unify contact page and footer`).
4. **When in doubt**: Ask the user before making disruptive alterations to live portfolio pages.
