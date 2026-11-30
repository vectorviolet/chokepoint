"""Build the browser version of the game with pygbag (issue #152, ADR 0010).

    uv run python scripts/build_web.py                 # stage, build, write build/web/
    uv run python scripts/build_web.py --stage-only    # offline after uv sync; skips pygbag
    uv run python scripts/build_web.py --check-limits  # check build/web against itch.io

The build itself (staging, PyYAML, the loading page, pygbag, the itch.io limits) is
pygamine's `pygamine.devtools.web_build`; this file only says what is Chokepoint's.
"""

from pathlib import Path

from pygamine.devtools.web_build import LogoImage, WebBuildConfig, main

ROOT = Path(__file__).resolve().parent.parent

CONFIG = WebBuildConfig(
    name="chokepoint",
    display_name="Chokepoint",
    logo=LogoImage(
        Path("assets/images/branding/logo.png"),
        alt="Chokepoint",
        width="min(80vw, 900px)",
    ),
    icon=Path("assets/images/icon/icon_64.png"),
    copied_dirs=("config", "assets"),
    excluded_assets=(
        "maps/tiled_project.tiled-project",  # the Tiled editor project
        "images/icon",  # the window icon: desktop only; the favicon reaches pygbag via `icon`
    ),
)

if __name__ == "__main__":
    raise SystemExit(main(CONFIG, ROOT))
