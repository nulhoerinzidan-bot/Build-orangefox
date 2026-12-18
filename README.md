# OrangeFox Builder — Advan

Static frontend for the minimal black UI: side-by-side `boot` and `vendor_boot` selectors, Upload/Make controls, and a GitHub Actions run link area.

## Current state

- GitHub Pages deployment workflow is included.
- The page can select local image files and open a supplied Actions run URL.
- **Upload and Make are not wired yet.** A static public page cannot safely hold a GitHub token, and this repository does not yet contain a verified device-specific OrangeFox build recipe.
- No firmware image is committed by this project.

## Required before real builds

1. A verified device tree/recovery device configuration for the exact Advan model and variant.
2. Compatible kernel source/configuration and the correct recovery build target.
3. A private upload service (preferably a narrowly scoped GitHub App) that validates files, stores them temporarily, and dispatches a workflow. Never place a Personal Access Token in `index.html`.
4. A workflow that reports real named steps/progress and publishes the build artifact.

Do not flash an output until it has been checked against the exact device variant and partition layout.
