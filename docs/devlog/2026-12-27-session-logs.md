# Session logs and a Logs button in Settings
<!-- index | refs: #263, PR #264 | area: Tooling, settings -->

**Date:** 2026-12-27 · **Area:** Tooling, settings · **Issue:** [#263](https://github.com/vectorviolet/chokepoint/issues/263) · **PR:** [#264](https://github.com/vectorviolet/chokepoint/pull/264)

## Context

A downloaded game has no console, so a crash on a play-tester's computer left nothing to look at.
pygamine 2.1.0 has the log module (its ADR 0015): a file per session (the newest 10), the traceback
and a message box on a crash, and a notice on the next start. #263 is Chokepoint's part.

## Decision

Asked by the owner: logs for every game, a logs folder button in Settings, and the crash shown right
away. The engine decides where the files are and what the crash box says. Chosen by Claude, for
review in the PR:

- **The button's place:** a LOGS row at the bottom of the GAME tab, a setting row like the others
  with one button, OPEN FOLDER, as wide as the control column. The row is hidden where there is no
  folder to open (the browser, Android, a session without a log file).
- **What is logged:** run started (new or loaded), wave cleared, run won, lost or left, saving the
  run, saving the settings, and a saved run that can't be read. Nothing per frame.
- **The web:** the log is set up there too, without files. The web entry point has no
  `logs.run_guarded()`: under pygbag `asyncio.run` returns at once, so there is nothing to guard.
- **The crash notice:** translated in `config/lang`, and it names the place: Settings > Game > Logs.
- **Closing the window during the splash:** the engine raises `SystemExit` there without ending the
  log session, so the next start reported a crash. `Game.show_splash` ends the session first.

## Rejected alternatives

- A third button between Back and Reset: it would show on every tab, but that line holds the page's
  own two actions.
- A button under the tabs in the left strip: it would look like a sixth tab.

## Result

<img src="img/263-settings-logs.png" width="640">

## Revisit if

- The GAME tab runs out of rows (it has room for two more).
