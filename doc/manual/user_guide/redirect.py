"""Answer links to the old User Guide with the matching Manual page.

The User Guide was one page, `RobotFrameworkUserGuide.html`, at the root of
each version (`/robotframework/7.5/RobotFrameworkUserGuide.html#test-setup`,
`/robotframework/latest/...`). This hook writes a page of that name into every
build, so such links keep working in the Manual's versions as well: a script
there sends each User Guide anchor to its place in the Manual.

Where an anchor goes is decided at build time:

1. An anchor in `ANCHORS` goes where it says.
2. Otherwise it goes to the same id, or one that differs only in punctuation
   (`if-else-syntax` and `ifelse-syntax`), on the Manual page of its chapter.
   The chapter is the closest section containing the anchor that is listed in
   `CHAPTERS`. If that page has no such id but exactly one other page has,
   the anchor goes there.
3. Otherwise it goes to the top of the chapter's page.

The anchors and the sections containing them are recorded in `anchors.json`
(see `extract_anchors.py`). The glossary repeats many terms as ids, so it is
never a target. An unknown anchor or a link without one leads to the Manual's
home page.

A chapter page missing from the build is a warning, which fails `build`. So is
an `ANCHORS` entry whose id is not on its page.
"""

import json
import logging
import re
from collections import defaultdict
from pathlib import Path

from mkdocs.plugins import event_priority

log = logging.getLogger("properdocs.user_guide")

ANCHORS_FILE = Path(__file__).parent / "anchors.json"
OUTPUT = "RobotFrameworkUserGuide.html"

# User Guide sections and the Manual pages that took over their content,
# relative to the site root. Listing a section also sends every anchor inside
# it to its page, unless a closer section is listed as well.
CHAPTERS = {
    "getting-started": "",
    "installation-instructions": "install/",
    "creating-test-data": "syntax/",
    "test-data-syntax": "syntax/data/",
    "creating-test-cases": "syntax/tests/",
    "creating-tasks": "syntax/tasks/",
    "creating-test-suites": "syntax/suites/",
    "using-test-libraries": "syntax/libraries/",
    "variables": "syntax/variables/",
    "creating-user-keywords": "syntax/user_keywords/",
    "resource-and-variable-files": "syntax/resource_files/",
    "variable-files": "syntax/variable_files/",
    "control-structures": "syntax/control/",
    "advanced-features": "syntax/advanced/",
    "executing-test-cases": "execution/",
    "basic-usage-1": "execution/basics/",
    "test-execution": "execution/tests/",
    "task-execution": "execution/tasks/",
    "post-processing-outputs": "execution/post_processing/",
    "configuring-execution": "execution/configuration/",
    "execution-artifacts": "execution/results/",
    "extending-robot-framework": "extend/",
    "creating-test-libraries": "extend/libraries/",
    "dynamic-library-api": "extend/dynamic/",
    "remote-library-interface": "extend/remote/",
    "listener-interface": "extend/listeners/",
    "parser-interface": "extend/parsing/",
    "supporting-tools": "extend/",
    "library-documentation-tool-libdoc": "extend/libdoc/",
    "appendices": "appendix/",
    "available-settings": "appendix/settings/",
    "command-line-options": "appendix/cli/",
    "translations": "appendix/translations/",
    "documentation-formatting": "appendix/doc_format/",
    "time-format": "appendix/time_format/",
    "evaluating-expressions": "appendix/expressions/",
    "registrations": "appendix/registrations/",
}

# Anchors whose content has a different name in the Manual.
ANCHORS = {
    "getting-more-information": "#guides-and-examples",
    "project-pages": "#guides-and-examples",
    "guides": "#guides-and-examples",
    "demonstrations": "#guides-and-examples",
    "support-forums": "#community-and-contributions",
    "installing-using-pip": "install/#installation-using-pip",
    "standard-libraries": "syntax/libraries/#using-standard-libraries",
    "external-libraries": "syntax/libraries/#using-external-libraries",
    "if-else-structures": "syntax/control/#ifelse-syntax",
    "if-else": "syntax/control/#ifelse-syntax",
    "try-except": "syntax/control/#tryexcept-syntax",
    "generated-result-files": "execution/basics/#generated-execution-artifacts",
    "output-xml": "execution/results/#output-file",
    "external-tools": "#external-libraries-and-tools",
    "test-data-clean-up-tool-tidy": "#external-libraries-and-tools",
    "tidy": "#external-libraries-and-tools",
}

_ID = re.compile(r'\sid="([^"]+)"')
# Not targets: the print page and the glossary repeat ids of other pages, the
# API reference and Libdoc output have ids of their own, the old User Guide page
# has none.
_SKIP = ("print_page/", "glossary/", "api/", "libraries/", "assets/", "search/",
         "legacy_user_guide/", "legacy_library/")


def normalize(id):
    """Drop punctuation that the User Guide and the Manual turn into ids differently."""
    return re.sub(r"[^a-z0-9]", "", id.lower())


def collect_ids(site_dir):
    """Map each id in the built pages to the pages (site root relative URLs) having it."""
    pages = defaultdict(set)
    for path in Path(site_dir).rglob("index.html"):
        url = path.parent.relative_to(site_dir).as_posix()
        url = "" if url == "." else url + "/"
        if url.startswith(_SKIP):
            continue
        for id in set(_ID.findall(path.read_text(encoding="UTF-8"))):
            pages[id].add(url)
    return pages


def resolve(anchors, ids):
    """Return `{user guide anchor: target}` and a list of problems.

    `anchors` maps each anchor to the sections containing it, `ids` each id in
    the Manual to the pages having it. Targets are relative to the site root.
    """
    pages = {url for urls in ids.values() for url in urls} | {""}
    normalized = defaultdict(set)
    for id, urls in ids.items():
        for url in urls:
            normalized[normalize(id)].add((url, id))
    problems = [f"Chapter page '{url}' of '{chapter}' does not exist."
                for chapter, url in CHAPTERS.items() if url not in pages]
    for anchor, target in ANCHORS.items():
        url, _, id = target.partition("#")
        if url not in ids.get(id, ()):
            problems.append(f"Target '{target}' of '{anchor}' does not exist.")
    targets = {}
    for anchor, sections in anchors.items():
        if anchor in ANCHORS:
            targets[anchor] = ANCHORS[anchor]
            continue
        chapter = next((CHAPTERS[s] for s in reversed([*sections, anchor])
                        if s in CHAPTERS), "")
        if anchor in CHAPTERS:
            targets[anchor] = chapter
            continue
        matches = normalized.get(normalize(anchor), set())
        on_page = sorted(id for url, id in matches if url == chapter)
        if on_page:
            # An exact match wins over one that differs in punctuation.
            id = anchor if anchor in on_page else on_page[0]
            targets[anchor] = f"{chapter}#{id}"
        elif len(matches) == 1:
            url, id = next(iter(matches))
            targets[anchor] = f"{url}#{id}"
        else:
            targets[anchor] = chapter
    return targets, problems


def render(targets):
    """The redirecting page. It lies at the site root, so targets are relative to it.

    `./` keeps a target such as `#guides-and-examples` from staying on this page.
    """
    targets = {anchor: f"./{target}" for anchor, target in targets.items()}
    mapping = json.dumps(targets, separators=(",", ":"), sort_keys=True)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex">
<title>Robot Framework User Guide</title>
<script>
// The User Guide is now the Robot Framework Manual. Send its anchors there.
const targets = {mapping};
const anchor = decodeURIComponent(location.hash.slice(1));
location.replace(new URL(targets[anchor] ?? "./", location.href));
</script>
</head>
<body>
<p>The Robot Framework User Guide is now the
<a href="./">Robot Framework Manual</a>.</p>
</body>
</html>
"""


@event_priority(100)    # Before build_checks.py counts the warnings.
def on_post_build(config):
    anchors = json.loads(ANCHORS_FILE.read_text(encoding="UTF-8"))
    targets, problems = resolve(anchors, collect_ids(config.site_dir))
    for problem in problems:
        log.warning("User Guide redirect: %s", problem)
    Path(config.site_dir, OUTPUT).write_text(render(targets), encoding="UTF-8")
    on_chapter_page = sum(1 for t in targets.values() if "#" not in t)
    log.info("User Guide redirect: %d anchors, %d of them to the top of a page.",
             len(targets), on_chapter_page)
