import importlib.util
import json
import re
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "user_guide" / "redirect.py"


def load_hook():
    spec = importlib.util.spec_from_file_location("user_guide_redirect", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CHAPTERS = {"creating-test-data": "syntax/", "creating-test-cases": "syntax/tests/"}
    module.ANCHORS = {}
    return module


IDS = {
    "syntax": {"syntax/"},
    "test-setup": {"syntax/tests/", "execution/tests/"},
    "templates-with-ifelse-structures": {"syntax/tests/"},
    "moved-section": {"extend/"},
    "everywhere": {"extend/", "execution/tests/"},
    "guides": {""},
}
TESTS = ["creating-test-data", "creating-test-cases"]


class ResolveTest(unittest.TestCase):
    def setUp(self):
        self.hook = load_hook()

    def resolve(self, anchor, sections=TESTS):
        targets, problems = self.hook.resolve({anchor: sections}, IDS)
        self.assertEqual(problems, [])
        return targets[anchor]

    def test_same_id_on_chapter_page(self):
        self.assertEqual(self.resolve("test-setup"), "syntax/tests/#test-setup")

    def test_id_differing_in_punctuation(self):
        self.assertEqual(self.resolve("templates-with-if-else-structures"),
                         "syntax/tests/#templates-with-ifelse-structures")

    def test_closest_listed_section_is_chapter(self):
        self.assertEqual(self.resolve("test-setup", ["creating-test-data", "other"]),
                         "syntax/")

    def test_id_only_on_another_page(self):
        self.assertEqual(self.resolve("moved-section"), "extend/#moved-section")

    def test_id_on_several_other_pages_goes_to_chapter(self):
        self.assertEqual(self.resolve("everywhere"), "syntax/tests/")

    def test_unknown_id_goes_to_chapter(self):
        self.assertEqual(self.resolve("removed-section"), "syntax/tests/")

    def test_chapter_itself_goes_to_top_of_its_page(self):
        self.assertEqual(self.resolve("creating-test-cases", ["creating-test-data"]),
                         "syntax/tests/")

    def test_outside_chapters_goes_to_home_page(self):
        self.assertEqual(self.resolve("removed-section", []), "")

    def test_explicit_target(self):
        self.hook.ANCHORS = {"project-pages": "#guides"}
        self.assertEqual(self.resolve("project-pages"), "#guides")

    def test_missing_chapter_page_and_target_are_problems(self):
        self.hook.CHAPTERS = {"gone": "gone/"}
        self.hook.ANCHORS = {"x": "syntax/#nothing"}
        _, problems = self.hook.resolve({}, IDS)
        self.assertEqual(problems, [
            "Chapter page 'gone/' of 'gone' does not exist.",
            "Target 'syntax/#nothing' of 'x' does not exist.",
        ])


class RenderTest(unittest.TestCase):
    def test_targets_are_relative_to_the_page(self):
        html = load_hook().render({"a": "syntax/#a", "b": "#guides", "c": ""})
        targets = json.loads(re.search(r"const targets = (\{.*?\});", html).group(1))
        self.assertEqual(targets, {"a": "./syntax/#a", "b": "./#guides", "c": "./"})


if __name__ == "__main__":
    unittest.main()
