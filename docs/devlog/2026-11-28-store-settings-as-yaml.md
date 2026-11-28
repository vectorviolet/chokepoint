# Store settings as YAML, a generated description and a drift check
<!-- index | refs: #206, PR #207 | area: Docs, release -->

**Date:** 2026-11-28 · **Area:** Docs, release · **Issue:** [#206](https://github.com/vectorviolet/chokepoint/issues/206) · **PR:** [#207](https://github.com/vectorviolet/chokepoint/pull/207)

## Context

The same problem and decision as Highrise's: itch.io has no API for editing a game page, and the
prose in `docs/store/README.md` drifted after the 1.1 releases (the kind of project, the platforms,
the browser version missing from the install text).

## Decision

Copy Highrise's model. The options (prose, YAML plus a generator, browser automation) and why
automation was rejected are in
[Highrise's devlog entry](https://github.com/vectorviolet/highrise/blob/main/docs/devlog/2026-11-28-store-settings-as-yaml.md)
and its [ADR 0005](https://github.com/vectorviolet/highrise/blob/main/docs/decisions/0005-store-settings-as-data.md);
not repeated here. Owner decisions: the kind of project is HTML, the author link is LinkedIn.

## Result

`docs/store/store.yaml`, `scripts/gen_store.py`, `scripts/check_store_drift.py` and the weekly
`store-drift.yml` workflow, copied from Highrise and kept game-agnostic. Two small generalizations
for this game: the banner may be null (not made yet, #174) and a game may have no GitHub-release-only
files. The description now says to play in the browser and mentions the in-game CREDITS page. The
Windows installer and the user-data saves folder ship with 1.2, so the live text leaves them out and
`store.yaml` has a TODO for the release.
