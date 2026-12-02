import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from init_macos import generate, TITLES
from template_support import Problem


def strings(keys):
    return json.dumps({"strings": {key: {"localizations": {
        language: {"stringUnit": {"value": "placeholder"}} for language in ("en", "zh-Hans")
    }} for key in keys}}).encode()


class MacOSInitializationTests(unittest.TestCase):
    def setUp(self):
        self.options = {"name": '星轨 Notes & "Friends"', "slug": "star-notes"}
        self.args = SimpleNamespace(app_module="OrbitNotes", bundle_id="org.example.OrbitNotes",
                                    name_zh="星轨 笔记", min_macos="15.4", version="1.2.3")
        self.files = {
            "StarterApp/StarterApp.swift": (b"com.example.StarterApp StarterApp", 0o644),
            "StarterApp/Localizable.xcstrings": (strings(TITLES), 0o644),
            "StarterApp/InfoPlist.xcstrings": (strings(["CFBundleDisplayName"]), 0o644),
            "StarterApp.xcodeproj/project.pbxproj": (
                b'PRODUCT_NAME = "StarterApp"; INFOPLIST_KEY_CFBundleDisplayName = "Starter App";', 0o644
            ),
            "StarterApp.xcodeproj/xcshareddata/xcschemes/StarterApp.xcscheme": (b"StarterAppTests", 0o644),
            "StarterApp/Assets.xcassets/AppIcon.appiconset/Icon-1024.png": (b"\x00\xff", 0o644),
            "StarterAppTests/PreferencesTests.swift": (b"@testable import StarterApp", 0o644),
            "scripts/package-release.sh": (b"StarterApp.app", 0o755),
            "Config/App.xcconfig": (b"MACOSX_DEPLOYMENT_TARGET = 15.0\nMARKETING_VERSION = 0.1.0\n"
                                    b"STARTER_BUNDLE_IDENTIFIER = com.example.StarterApp\n", 0o644),
            "docs/RELEASE-TEMPLATE.md": (b"core stays pinned", 0o644),
        }

    def test_renames_the_stack_and_localizes_display_names_without_touching_core(self):
        result = generate(self.files, self.options, self.args)
        self.assertEqual(result["app_module"], "OrbitNotes")
        self.assertIn("OrbitNotes.xcodeproj/xcshareddata/xcschemes/OrbitNotes.xcscheme", self.files)
        self.assertNotIn("StarterApp/StarterApp.swift", self.files)
        self.assertEqual(self.files["OrbitNotes/OrbitNotes.swift"][0], b"org.example.OrbitNotes OrbitNotes")
        self.assertEqual(self.files["OrbitNotesTests/PreferencesTests.swift"][0], b"@testable import OrbitNotes")
        self.assertEqual(self.files["scripts/package-release.sh"], (b"OrbitNotes.app", 0o755))
        self.assertEqual(self.files["docs/RELEASE-TEMPLATE.md"][0], b"core stays pinned")
        self.assertEqual(self.files["OrbitNotes/Assets.xcassets/AppIcon.appiconset/Icon-1024.png"][0], b"\x00\xff")
        catalog = json.loads(self.files["OrbitNotes/Localizable.xcstrings"][0])["strings"]
        self.assertEqual(catalog["app.settings"]["localizations"]["en"]["stringUnit"]["value"],
                         self.options["name"] + " Settings")
        self.assertEqual(catalog["app.title"]["localizations"]["zh-Hans"]["stringUnit"]["value"], "星轨 笔记")
        self.assertIn(b"15.4", self.files["Config/App.xcconfig"][0])

    def test_invalid_values_and_destination_conflicts_stop(self):
        for field, wrong in (("app_module", "SwiftUI"), ("bundle_id", "http://host/name"),
                             ("min_macos", "14.0"), ("version", "1.0beta"), ("name_zh", " ")):
            with self.subTest(field=field), self.assertRaises(Problem):
                generate(dict(self.files), self.options, SimpleNamespace(**{**vars(self.args), field: wrong}))
        self.files["OrbitNotes/OrbitNotes.swift"] = (b"manual text", 0o644)
        with self.assertRaisesRegex(Problem, "路径冲突"):
            generate(self.files, self.options, self.args)
