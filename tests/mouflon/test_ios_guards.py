"""Guards on the iOS companion's sources (MOUL-63), run with the Python tests on
every push, because Swift builds only in CI.

They mirror the garden's firm rules: the phone's microphone is analysed in memory
and nothing audio is ever written, logged or synced (AGENTS.md rule 3, companion
exception); no telemetry; every user-facing text is in the String Catalog, in
French and English."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
IOS = ROOT / "ios"
SWIFT = sorted(IOS.rglob("*.swift"))
CORE = sorted((IOS / "MouflonCore/Sources").rglob("*.swift"))
APP = IOS / "MouflonCompanion/App"
CATALOG = APP / "Localizable.xcstrings"


def code(path: Path) -> str:
    """The Swift source without its comments, so explanations may name the APIs."""
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", text)


def rel(path: Path) -> str:
    return str(path.relative_to(ROOT))


def test_there_are_swift_sources_to_check():
    assert CORE
    assert len(SWIFT) > len(CORE)


# APIs that write or keep sound. The walk listener reads the microphone into a
# buffer that lives only for one analysis; none of these may ever appear.
AUDIO_WRITERS = (
    "AVAudioRecorder",
    "AVAudioFile",
    "AVAssetWriter",
    "ExtAudioFile",
    "AudioFileCreate",
    "AudioFileWrite",
    "AVAudioSinkNode",
    "SFSpeechRecognizer",
)
AUDIO_EXTENSIONS = re.compile(
    r"\"[^\"\n]*\.(wav|m4a|caf|aac|aiff?|flac|opus)\"", re.IGNORECASE
)


@pytest.mark.parametrize("path", SWIFT, ids=rel)
def test_no_code_writes_or_keeps_sound(path):
    text = code(path)
    for api in AUDIO_WRITERS:
        assert api not in text, f"{rel(path)} uses {api}: sound is never written"
    assert not AUDIO_EXTENSIONS.search(text), f"{rel(path)} names an audio file"


FORBIDDEN_IN_CORE = (
    "import AVFoundation",
    "import AVFAudio",
    "import AudioToolbox",
    "import CoreAudio",
    "import Network",
    "import SwiftUI",
    "import UIKit",
    "URLSession",
    "FileManager.default.createFile",
    ".write(to:",
    "print(",
    "os_log",
    "Logger(",
)


@pytest.mark.parametrize("path", CORE, ids=rel)
def test_the_shared_logic_has_no_audio_network_ui_files_or_logs(path):
    text = code(path)
    for token in FORBIDDEN_IN_CORE:
        assert token not in text, (
            f"{rel(path)}: {token!r} is not allowed in MouflonCore"
        )


def test_the_app_shares_no_files_and_has_no_third_party_package():
    spec = (IOS / "project.yml").read_text(encoding="utf-8")
    for key in ("UIFileSharingEnabled", "LSSupportsOpeningDocumentsInPlace"):
        assert key not in spec, f"{key}: the app's files are never exposed"
    packages = re.search(r"^packages:\n((?:  .*\n)+)", spec, re.MULTILINE)
    names = set(re.findall(r"^  (\w[\w-]*):", packages.group(1), re.MULTILINE))
    # ONNX Runtime joins in the model sprint, pinned with its checksum. Anything
    # else (analytics, crash reporting, ads) needs an architecture decision.
    assert names <= {"MouflonCore", "onnxruntime"}, names


# --- language ------------------------------------------------------------------------


def catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def test_the_catalog_is_french_first_and_complete_in_both_languages():
    data = catalog()
    assert data["sourceLanguage"] == "fr"
    assert data["strings"]
    for key, entry in data["strings"].items():
        units = entry.get("localizations", {})
        for language in ("fr", "en"):
            unit = units.get(language, {}).get("stringUnit", {})
            assert unit.get("state") == "translated", f"{key}: {language} missing"
            assert unit.get("value", "").strip(), f"{key}: {language} empty"
        placeholders = {
            language: sorted(
                re.findall(r"%\w+", units[language]["stringUnit"]["value"])
            )
            for language in ("fr", "en")
        }
        assert placeholders["fr"] == placeholders["en"], key


def test_every_text_key_is_in_the_catalog_with_its_french_default():
    texts = (APP / "Texts.swift").read_text(encoding="utf-8")
    used = re.findall(
        r'String\(\s*localized:\s*"([^"]+)",\s*defaultValue:\s*"([^"]*)"', texts
    )
    assert used
    strings = catalog()["strings"]
    for key, default in used:
        assert key in strings, f"{key} is not in Localizable.xcstrings"
        assert strings[key]["localizations"]["fr"]["stringUnit"]["value"] == default


def test_no_user_facing_text_is_inline():
    for path in APP.glob("*.swift"):
        if path.name == "Texts.swift":
            continue
        text = code(path)
        inline = re.findall(r'\b(?:Text|Button|Label|navigationTitle)\(\s*"', text)
        assert not inline, f"{rel(path)}: user-facing text goes through Texts"
