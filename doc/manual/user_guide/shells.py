"""Open the old User Guides of gh-pages from the Manual's version menu.

Releases before the Manual have their User Guide in the folder of their version
on gh-pages (7.5/RobotFrameworkUserGuide.html, 7.5/libraries/BuiltIn.html).
This script makes them versions of the Manual's version menu:

- It writes 7.5/index.html, the page `legacy_user_guide/` of a deployed Manual
  version (`overrides/frame_shell.html`) that shows the User Guide below the
  Manual's header, and 7.5/libraries/BuiltIn/index.html, the page
  `legacy_library/` that shows 7.5/libraries/BuiltIn.html, for each Libdoc page
  of the release. Links, styles and scripts of the pages are rewritten to point
  to that Manual version; the pages' base stays the release's folder, as
  Material reads the current version from it. Instant navigation is turned off
  for the pages. Run it again after a deployment to give the pages the Manual's
  current header.
- The pages get their own title, description and URL for link previews.
- It writes 7.5/sitemap.xml with these pages, which the version menu needs to
  keep a library's page when switching versions.
- It adds the releases to versions.json, with `dev` first. The menu shows the newest release of
  each minor version, counting Manual releases as well; the others, and
  pre-releases, get mike's `hidden` property. They all stay at their URLs.

An old User Guide folder has RobotFrameworkUserGuide.html and no search index,
which every Manual version has. `latest/` is never one: it is mike's alias.

Usage, with a checkout of gh-pages:

    python doc/manual/user_guide/shells.py GH_PAGES_DIR [--source VERSION]

The source is the Manual version with the `latest` alias, else `dev`.
"""

import argparse
import html as html_module
import json
import posixpath
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from mike.versions import Versions

PAGE = "legacy_user_guide"
LIBRARY_PAGE = "legacy_library"
_LIBRARY = re.compile(r"\w+")
_ATTRIBUTE = re.compile(r'(\s(?:href|src)=")([^"]*)(")')
_CONFIG = re.compile(r'(<script id="__config" type="application/json">)(.*?)(</script>)', re.S)
_CANONICAL = re.compile(r'\s*<link rel="canonical"[^>]*>')
_TITLE = re.compile(r"<title>.*?</title>", re.S)
_META = re.compile(r'(<meta (?:name|property)="([^"]+)" content=")[^"]*(")')
_RELEASE = re.compile(r"\d+(\.\d+)*")


def rewrite_url(url, source, folder, page=PAGE):
    """Make a URL of `<source>/<page>/` work in `<folder>/`."""
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or url.startswith(("/", "#")) or not parts.path:
        return url
    target = posixpath.normpath(posixpath.join(f"/{source}/{page}/", parts.path))
    path = posixpath.relpath(target, f"/{folder}")
    if parts.path.endswith(("/", ".")) and not path.endswith("/"):
        path += "/"
    return urlunsplit(("", "", path, parts.query, parts.fragment))


def shell(html, source, folder, dark=True, page=PAGE):
    """The page of `<folder>/`, from the page built in `<source>/<page>/`.

    `folder` is a release's folder (7.5) for the User Guide, its library's
    folder (7.5/libraries/BuiltIn) for a Libdoc page. `dark` tells whether the
    document has dark colours. Without them, its frame stays light in the dark
    scheme.
    """
    def attribute(match):
        return match.group(1) + rewrite_url(match.group(2), source, folder, page) + match.group(3)

    def config(match):
        data = json.loads(match.group(2))
        # The release's folder, whose name Material takes as the current version.
        data["base"] = posixpath.relpath("/", f"/{folder.split('/', 1)[1]}") if "/" in folder else "."
        data["search"] = rewrite_url(data["search"], source, folder, page)
        # Instant navigation would reload the page in place on a change of the
        # fragment, replacing the frame without running the page's script.
        data["features"] = [f for f in data["features"] if not f.startswith("navigation.instant")]
        return match.group(1) + json.dumps(data) + match.group(3)

    html = _ATTRIBUTE.sub(attribute, html)
    html = _CONFIG.sub(config, html)
    if not dark:
        html = html.replace('<iframe id="rf-frame"',
                            '<iframe id="rf-frame" data-color-scheme="light"', 1)
    return _CANONICAL.sub("", html)


def preview(html, url, title, description):
    """Give the page its own title, description and URL for link previews.

    The page is a copy of a template page, whose tags describe the template.
    The card image stays the template's: it names no version.
    """
    values = {
        "description": description,
        "og:title": title, "twitter:title": title,
        "og:description": description, "twitter:description": description,
        "og:url": url,
    }

    def meta(match):
        value = values.get(match.group(2))
        if value is None:
            return match.group(0)
        return match.group(1) + html_module.escape(value) + match.group(3)

    html = _TITLE.sub(lambda m: f"<title>{html_module.escape(title)}</title>", html, count=1)
    return _META.sub(meta, html)


def has_dark_colours(folder):
    guide = (folder / "RobotFrameworkUserGuide.html").read_text(encoding="UTF-8", errors="replace")
    return "prefers-color-scheme: dark" in guide


def libdoc_has_dark_colours(path):
    """Libdoc has a dark theme, set through `data-theme`, from 4.0 on."""
    return "data-theme" in path.read_text(encoding="UTF-8", errors="replace")


def libraries(folder):
    """Names of the Libdoc pages in `<folder>/libraries/`."""
    return sorted(path.stem for path in (folder / "libraries").glob("*.html")
                  if _LIBRARY.fullmatch(path.stem))


def legacy_folders(site):
    return sorted(
        path.parent.name
        for path in site.glob("*/RobotFrameworkUserGuide.html")
        if path.parent.name != "latest"
        and not (path.parent / "search/search_index.json").exists()
    )


def minor(version):
    return tuple(int(part) for part in version.split(".")[:2])


def sitemap(url, pages):
    """A sitemap of `pages`, relative to the release's folder at `url`.

    Material's version menu opens the current page in the selected version if
    that version's sitemap has it, else the version's home page.
    """
    urls = "".join(f"    <url><loc>{html_module.escape(url + page)}</loc></url>\n"
                   for page in ["", *pages])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}</urlset>\n")


def site_url(site, source):
    """The site's URL: the parent of the first entry, the home page, of the
    source version's sitemap (mike may list it under an alias)."""
    text = (site / source / "sitemap.xml").read_text(encoding="UTF-8")
    home = re.search(r"<loc>\s*([^<\s]+)", text).group(1)
    return home.rstrip("/").rsplit("/", 1)[0] + "/"


def dev_first(text):
    """Put `dev` at the top of the version menu, which lists versions.json in order.

    mike sorts the versions, which puts `dev` after `beta`.
    """
    versions = json.loads(text)
    versions.sort(key=lambda info: info["version"] != "dev")
    return json.dumps(versions, indent=2)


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
    # Manual versions deployed before the library pages have no such page.
    library_file = args.site / source / LIBRARY_PAGE / "index.html"
    library_template = library_file.read_text(encoding="UTF-8") if library_file.exists() else None
    legacy = legacy_folders(args.site)
    url = site_url(args.site, source)
    library_count = 0
    for folder in legacy:
        page = shell(template, source, folder, has_dark_colours(args.site / folder))
        page = preview(page, f"{url}{folder}/", f"Robot Framework User Guide {folder}",
                       f"The User Guide of Robot Framework {folder}.")
        (args.site / folder / "index.html").write_text(page, encoding="UTF-8")
        names = libraries(args.site / folder) if library_template else []
        (args.site / folder / "sitemap.xml").write_text(
            sitemap(f"{url}{folder}/", [f"libraries/{name}/" for name in names]),
            encoding="UTF-8")
        for name in names:
            libdoc = args.site / folder / "libraries" / f"{name}.html"
            page = shell(library_template, source, f"{folder}/libraries/{name}",
                         libdoc_has_dark_colours(libdoc), LIBRARY_PAGE)
            page = preview(page, f"{url}{folder}/libraries/{name}/",
                           f"{name} - Robot Framework {folder}",
                           f"Keyword documentation of the {name} standard library "
                           f"of Robot Framework {folder}.")
            target = args.site / folder / "libraries" / name / "index.html"
            target.parent.mkdir(exist_ok=True)
            target.write_text(page, encoding="UTF-8")
            library_count += 1
    update_versions(versions, legacy)
    versions_file.write_text(dev_first(versions.dumps()) + "\n", encoding="UTF-8")
    print(f"{len(legacy)} old User Guides and {library_count} Libdoc pages open "
          f"with the header of Manual {source}.")


if __name__ == "__main__":
    sys.exit(main())
