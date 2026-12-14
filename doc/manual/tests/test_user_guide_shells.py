import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

from mike.versions import Versions

SCRIPT = Path(__file__).resolve().parents[1] / "user_guide" / "shells.py"


def load_script():
    spec = importlib.util.spec_from_file_location("user_guide_shells", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shells = load_script()


class RewriteUrlTest(unittest.TestCase):
    def rewrite(self, url):
        return shells.rewrite_url(url, "dev", "7.5")

    def test_pages_and_assets_of_the_manual_version(self):
        self.assertEqual(self.rewrite("../syntax/"), "../dev/syntax/")
        self.assertEqual(self.rewrite("../assets/x.css?v=1"), "../dev/assets/x.css?v=1")
        self.assertEqual(self.rewrite("../install/#pip"), "../dev/install/#pip")

    def test_home_page_keeps_trailing_slash(self):
        self.assertEqual(self.rewrite(".."), "../dev/")
        self.assertEqual(self.rewrite("../"), "../dev/")

    def test_site_root(self):
        self.assertEqual(self.rewrite("../../"), "../")

    def test_other_urls_unchanged(self):
        for url in ["https://robotframework.org/", "/robotframework/", "#top", "", "//cdn/x.js"]:
            self.assertEqual(self.rewrite(url), url)


class ShellTest(unittest.TestCase):
    PAGE = """<link rel="canonical" href="https://x/dev/legacy_user_guide/">
<a href="../syntax/" class="md-tabs__link">Syntax</a>
<script id="__config" type="application/json">{"base": "..", "search": "../assets/search.js",
 "features": ["navigation.instant", "navigation.instant.progress", "navigation.tabs"]}</script>"""

    def test_page(self):
        html = shells.shell(self.PAGE, "dev", "7.5")
        self.assertNotIn("canonical", html)
        self.assertIn('href="../dev/syntax/"', html)
        config = json.loads(re.search(r'json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(config, {"base": ".", "search": "../dev/assets/search.js",
                                  "features": ["navigation.tabs"]})


    def test_library_page(self):
        page = self.PAGE.replace("legacy_user_guide", "legacy_library")
        html = shells.shell(page, "dev", "7.5/libraries/BuiltIn", page="legacy_library")
        self.assertIn('href="../../../dev/syntax/"', html)
        config = json.loads(re.search(r'json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(config["base"], "../..")
        self.assertEqual(config["search"], "../../../dev/assets/search.js")

    def test_frame_without_dark_colours_is_light(self):
        page = '<iframe id="rf-frame" title="x"></iframe>'
        self.assertNotIn("data-color-scheme", shells.shell(page, "dev", "7.5"))
        self.assertIn('<iframe id="rf-frame" data-color-scheme="light" title="x">',
                      shells.shell(page, "dev", "4.1.1", dark=False))


class UpdateVersionsTest(unittest.TestCase):
    def visible(self, manual, legacy):
        versions = Versions()
        for version in manual:
            versions.add(version)
        shells.update_versions(versions, legacy)
        return [str(v.version) for v in versions
                if not (v.properties or {}).get("hidden")]

    def test_newest_release_per_minor_version(self):
        self.assertEqual(self.visible(["dev"], ["7.4", "7.4.1", "7.4.2", "7.5", "7.5.1", "7.5rc1"]),
                         ["dev", "7.5.1", "7.4.2"])

    def test_manual_release_hides_old_user_guide_of_same_minor(self):
        self.assertEqual(self.visible(["7.5.2"], ["7.5", "7.5.1", "7.4.2"]),
                         ["7.5.2", "7.4.2"])

    def test_hidden_removed_when_release_becomes_newest_again(self):
        versions = Versions()
        versions.add("7.5.1").set_property("hidden", True)
        shells.update_versions(versions, ["7.5.1"])
        self.assertIsNone(versions["7.5.1"].properties)


class PreviewTest(unittest.TestCase):
    def test_title_description_and_url(self):
        page = """<title>User Guide - Robot Framework Manual</title>
<meta name="description" content="Template">
<meta property="og:title" content="User Guide - Robot Framework Manual" />
<meta property="og:url" content="https://x/m/beta/legacy_user_guide/" />
<meta property="og:image" content="https://x/m/beta/assets/images/social/legacy_user_guide.png" />
<meta property="twitter:description" content="Template" />"""
        html = shells.preview(page, "https://x/m/7.5/", "Guide 7.5", "A & B")
        self.assertIn("<title>Guide 7.5</title>", html)
        self.assertIn('<meta name="description" content="A &amp; B">', html)
        self.assertIn('<meta property="og:title" content="Guide 7.5" />', html)
        self.assertIn('<meta property="og:url" content="https://x/m/7.5/" />', html)
        self.assertIn('<meta property="twitter:description" content="A &amp; B" />', html)
        self.assertIn("social/legacy_user_guide.png", html)


class DevFirstTest(unittest.TestCase):
    def test_dev_moves_to_top(self):
        text = json.dumps([{"version": "beta"}, {"version": "dev"}, {"version": "7.5"}])
        self.assertEqual([v["version"] for v in json.loads(shells.dev_first(text))],
                         ["dev", "beta", "7.5"])


class LegacyFoldersTest(unittest.TestCase):
    def test_folders_with_user_guide_and_without_search_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            for folder in ["7.5", "latest", "dev"]:
                (site / folder).mkdir()
                (site / folder / "RobotFrameworkUserGuide.html").touch()
            (site / "dev/search").mkdir()
            (site / "dev/search/search_index.json").touch()
            self.assertEqual(shells.legacy_folders(site), ["7.5"])


class LibrariesTest(unittest.TestCase):
    def test_libdoc_pages_of_a_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(shells.libraries(folder), [])
            (folder / "libraries").mkdir()
            for name in ["BuiltIn.html", "XML.html", "BuiltIn.json", "index-old.html"]:
                (folder / "libraries" / name).touch()
            self.assertEqual(shells.libraries(folder), ["BuiltIn", "XML"])


class SitemapTest(unittest.TestCase):
    def test_home_page_and_libraries(self):
        xml = shells.sitemap("https://x/m/7.5/", ["libraries/BuiltIn/"])
        self.assertEqual(re.findall(r"<loc>(.*?)</loc>", xml),
                         ["https://x/m/7.5/", "https://x/m/7.5/libraries/BuiltIn/"])

    def test_site_url_from_sitemap_of_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "beta").mkdir()
            (site / "beta/sitemap.xml").write_text(
                "<urlset><url>\n <loc>https://x/m/latest/</loc></url>"
                "<url><loc>https://x/m/latest/syntax/</loc></url></urlset>")
            self.assertEqual(shells.site_url(site, "beta"), "https://x/m/")


if __name__ == "__main__":
    unittest.main()
