"""Open the old User Guides of gh-pages from the Manual's version menu.

Releases before the Manual have their User Guide in the folder of their version
on gh-pages (7.5/RobotFrameworkUserGuide.html, 7.5/libraries/BuiltIn.html).
This script makes them versions of the Manual's version menu:

- It writes 7.5/index.html, the page `legacy_user_guide/` of a deployed Manual
  version (`overrides/user_guide_shell.html`) that shows the User Guide below the
  Manual's header. Links, styles and scripts of the page are rewritten to point
  to that Manual version; the page's base stays in the release's folder, as
  Material reads the current version from it. Instant navigation is turned off
  for the page. Run it again after a deployment
  to give the pages the Manual's current header.
- It adds the releases to versions.json. The menu shows the newest release of
  each minor version, counting Manual releases as well; the others, and
  pre-releases, get mike's `hidden` property. They all stay at their URLs.

An old User Guide folder has RobotFrameworkUserGuide.html and no search index,
which every Manual version has. `latest/` is never one: it is mike's alias.

Usage, with a checkout of gh-pages:

    python doc/manual/user_guide/shells.py GH_PAGES_DIR [--source VERSION]

The source is the Manual version with the `latest` alias, else `dev`.
"""

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from mike.versions import Versions

PAGE = "legacy_user_guide"
_ATTRIBUTE = re.compile(r'(\s(?:href|src)=")([^"]*)(")')
_CONFIG = re.compile(r'(<script id="__config" type="application/json">)(.*?)(</script>)', re.S)
_CANONICAL = re.compile(r'\s*<link rel="canonical"[^>]*>')
_RELEASE = re.compile(r"\d+(\.\d+)*")


def rewrite_url(url, source, folder):
    """Make a URL of `<source>/legacy_user_guide/` work in `<folder>/`."""
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or url.startswith(("/", "#")) or not parts.path:
        return url
    target = posixpath.normpath(posixpath.join(f"/{source}/{PAGE}/", parts.path))
    path = posixpath.relpath(target, f"/{folder}")
    if parts.path.endswith(("/", ".")) and not path.endswith("/"):
        path += "/"
    return urlunsplit(("", "", path, parts.query, parts.fragment))


def shell(html, source, folder, dark=True):
    """The page of `<folder>/`, from the page built in `<source>/legacy_user_guide/`.

    `dark` tells whether the User Guide has dark colours (`prefers-color-scheme`,
    from 4.1.2 on). Without them, its frame stays light in the dark scheme.
    """
    def attribute(match):
        return match.group(1) + rewrite_url(match.group(2), source, folder) + match.group(3)

    def config(match):
        data = json.loads(match.group(2))
        data["base"] = "."
        data["search"] = rewrite_url(data["search"], source, folder)
        # Instant navigation would reload the page in place on a change of the
        # fragment, replacing the frame without running the page's script.
        data["features"] = [f for f in data["features"] if not f.startswith("navigation.instant")]
        return match.group(1) + json.dumps(data) + match.group(3)

    html = _ATTRIBUTE.sub(attribute, html)
    html = _CONFIG.sub(config, html)
    if not dark:
        html = html.replace('<iframe id="rf-user-guide"',
                            '<iframe id="rf-user-guide" data-color-scheme="light"', 1)
    return _CANONICAL.sub("", html)


def has_dark_colours(folder):
    guide = (folder / "RobotFrameworkUserGuide.html").read_text(encoding="UTF-8", errors="replace")
    return "prefers-color-scheme: dark" in guide


def legacy_folders(site):
    return sorted(
        path.parent.name
        for path in site.glob("*/RobotFrameworkUserGuide.html")
        if path.parent.name != "latest"
        and not (path.parent / "search/search_index.json").exists()
    )


def minor(version):
    return tuple(int(part) for part in version.split(".")[:2])


def update_versions(versions, legacy):
    """Add the old releases to `versions`, hiding all but the newest per minor version."""
    for folder in legacy:
        if not versions.find(folder):
            versions.add(folder)
    newest = {}
    for info in versions:    # Newest first: mike sorts the versions.
        version = str(info.version)
        if _RELEASE.fullmatch(version):
            newest.setdefault(minor(version), version)
    for folder in legacy:
        info = versions[folder]
        if not _RELEASE.fullmatch(folder) or newest[minor(folder)] != folder:
            info.set_property("hidden", True)
        elif info.properties:
            info.properties.pop("hidden", None)
            info.properties = info.properties or None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("site", type=Path, help="checkout of gh-pages")
    parser.add_argument("--source", help="Manual version to take the page from")
    args = parser.parse_args(argv)
    versions_file = args.site / "versions.json"
    versions = Versions.loads(versions_file.read_text(encoding="UTF-8"))
    # Under the version's own name: an alias folder may hold redirects only.
    source = versions.find(args.source or ("latest" if versions.find("latest") else "dev"),
                           strict=True)[0]
    template = (args.site / source / PAGE / "index.html").read_text(encoding="UTF-8")
    legacy = legacy_folders(args.site)
    for folder in legacy:
        page = shell(template, source, folder, has_dark_colours(args.site / folder))
        (args.site / folder / "index.html").write_text(page, encoding="UTF-8")
    update_versions(versions, legacy)
    versions_file.write_text(versions.dumps() + "\n", encoding="UTF-8")
    print(f"{len(legacy)} old User Guides open with the header of Manual {source}.")


if __name__ == "__main__":
    sys.exit(main())
