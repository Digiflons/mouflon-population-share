"""Guards on the App's start script (app/run.sh)."""

from pathlib import Path

RUN_SH = (Path(__file__).resolve().parents[2] / "app" / "run.sh").read_text()


def test_media_folder_prepared_before_dropping_privileges():
    # The App runs unprivileged; Home Assistant's /media is root-owned (MOUL-48, 0.8.1).
    prepare = RUN_SH.index(
        "install -d -o mouflon -g mouflon -m 0755 /media/mouflon_population"
    )
    assert prepare < RUN_SH.index("exec setpriv")


def test_only_its_own_media_folder_is_touched():
    media_lines = [
        line
        for line in RUN_SH.splitlines()
        if "/media" in line and not line.lstrip().startswith("#")
    ]
    assert media_lines
    for line in media_lines:
        for token in line.split():
            if token.startswith("/media"):
                assert token in {"/media", "/media/mouflon_population"}, line
    assert "chown -R /media " not in RUN_SH
    assert "--no-dereference" in RUN_SH
