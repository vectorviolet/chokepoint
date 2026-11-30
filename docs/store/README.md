# Store page (itch.io)

The itch.io page at <https://umutcanekinci.itch.io/chokepoint> is edited by hand on itch.io, which
has no API for editing a game page. What goes into it lives in data, not prose:

- [`store.yaml`](store.yaml): the one source for every edit-page field (tagline, kind, platforms,
  genre, tags, uploads, browser embed, AI disclosure, install text, media files, theme, the
  description's text).
- [`CHECKLIST.md`](CHECKLIST.md) and [`description.html`](description.html): generated from it. The
  checklist says field by field what to set on the edit page; the description is pasted in HTML mode.
  Don't edit them by hand.
- `cover.png`: the cover (630x500), the bomb run on the upper road, chosen by the owner. How it was
  made: `scripts/capture_readme.py --covers <folder>` (see the
  [store media devlog entry](../devlog/2026-11-09-store-media.md)).

## Changing the page

1. Edit `store.yaml` (the facts) and run `uv run python scripts/gen_store.py gen`. The script also checks
   the YAML against the repo and fails with one message per mismatch: the version in `pyproject.toml`
   (and the latest git tag), the release workflow's butler channels and platforms, the languages in
   `config/lang/`, the tag count, and that every listed file exists. `check` fails when the
   committed outputs are stale; `tests/test_store.py` runs it in CI.
2. Paste `description.html` into the description field and set the fields `CHECKLIST.md` lists.
3. A weekly workflow (`.github/workflows/store-drift.yml`, also runnable by hand) fetches the public
   page, compares it with the YAML (pygamine's reusable workflow, pinned to a commit) and keeps one issue open, titled
   "itch.io page differs from docs/store", while they differ. Run it locally with
   `uv run python scripts/gen_store.py drift`; `tests/fixtures/itch_chokepoint.html` is a saved copy of the live page for the drift tests. The release workflow only uploads builds with
   Butler; it never touches the page text.

When the game changes in a way players see (controls, features, towers), update `store.yaml` in the
same PR, regenerate and paste again. The installer and the user-data saves folder are not on the
page yet: `store.yaml` has a TODO for the 1.2 release. The reasoning for this setup is in
[Highrise's ADR 0005](https://github.com/vectorviolet/highrise/blob/main/docs/decisions/0005-store-settings-as-data.md)
and the [devlog entry](../devlog/2026-11-28-store-settings-as-yaml.md).

## Why these values

- **Kind of project:** HTML, because the browser build is the page's main upload; the desktop zips
  are extra downloads.
- **Genre and tags:** Strategy and Survival, as on the live page. Tags are at most 10, and itch.io
  says not to repeat the genre or the platforms (the generator checks both).
- **AI disclosure:** the answers match the description's line. Code (Claude Code as a coding
  assistant) and Text (the store text, README and Turkish strings were drafted with Claude and
  reviewed by the owner) are ticked. Graphics is not: the art is Kenney's and La Red Games' packs and
  the logo was made by the owner in Canva. Not Sounds: Kenney's packs and Sakura Girl's music.
- **Screenshots:** itch.io wants at least 4 (1920x1080 in `docs/screenshots/`). They show apart from
  the description, so the description embeds only the preview GIF. `scripts/capture_readme.py`
  retakes them all.
- **Images:** `description.html` links the GIF from GitHub so it works when pasted as is. Better:
  upload `docs/preview.gif` through itch.io's editor and swap the image for the uploaded one, so it
  loads fast and doesn't break if the file moves in the repo.
- **GitHub social preview:** `docs/design/social-preview.png` (1280x640, GitHub's 2:1), built by
  `scripts/make_social_preview.py` from the HUD-hidden screenshot and the logo. It is a stopgap:
  remake it from the store banner art when #174 delivers it. Upload it by hand in the repository's
  Settings > Social preview (GitHub has no API for it).
- **Browser embed:** 1280 x 720 with the Fullscreen button; mobile friendly stays off because the
  game needs a mouse.
- **Banner and trailer:** not made yet, tracked in #174.

## Theme contrast

Contrast (WCAG ratio, 4.5 is the readable minimum for body text): white text is fine on BG 2 (7.9)
but weak on the bright BG (1.9); the red link `#fa5c5c` is weak on both (2.5 on BG 2, 1.7 on BG).
Which areas of the page use BG and which BG 2 depends on the layout, so check the live page. If text
sits on the bright green, use dark text such as `#0B2E12` (8.0 on BG) or move it onto BG 2; a link
color of `#FFE278` (the logo's yellow, 6.2 on BG 2) reads well on the dark green. The theme values
as set now are in `store.yaml`.
