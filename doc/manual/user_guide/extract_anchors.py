"""Extract the link targets of the old User Guide into `anchors.json`.

The User Guide was one HTML page, `RobotFrameworkUserGuide.html`, and links to
it point to its anchors: `RobotFrameworkUserGuide.html#test-setup`. The Manual
answers such links with a page of the same name that sends each anchor to its
place in the Manual (see `redirect.py`). This script records the anchors once;
the User Guide source is no longer in the repository.

An anchor is the id of a section or of an explicit link target. For each one
the ids of the sections containing it are recorded, outermost first, so that
`redirect.py` can fall back to the Manual page of the enclosing chapter.

Run with the User Guide of the last release that had one, from gh-pages:

    git show origin/gh-pages:7.5.1/RobotFrameworkUserGuide.html > ug.html
    python doc/manual/user_guide/extract_anchors.py ug.html
"""

import json
import sys
from html.parser import HTMLParser
from pathlib import Path

OUTPUT = Path(__file__).parent / "anchors.json"


class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections = []    # Ids of the open sections, None for other divs.
        self.anchors = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            id = attrs.get("id") if attrs.get("class") == "section" else None
            if id:
                self._add(id)
            self.sections.append(id)
        # Explicit targets (`.. _name:`) are empty spans with only an id.
        elif tag == "span" and set(attrs) == {"id"}:
            self._add(attrs["id"])

    def handle_endtag(self, tag):
        if tag == "div":
            self.sections.pop()

    def _add(self, id):
        self.anchors[id] = [s for s in self.sections if s]


def main(path):
    parser = AnchorParser()
    parser.feed(Path(path).read_text(encoding="UTF-8"))
    lines = [f"{json.dumps(id)}: {json.dumps(sections)}"
             for id, sections in parser.anchors.items()]
    OUTPUT.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="UTF-8")
    print(f"{len(parser.anchors)} anchors written to {OUTPUT}.")


if __name__ == "__main__":
    main(*sys.argv[1:])
