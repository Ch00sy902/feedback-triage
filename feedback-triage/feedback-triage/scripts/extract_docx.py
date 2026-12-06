"""Read Word body paragraphs and comment ranges. Emit JSON on stdout."""

import argparse
import json
from pathlib import Path
import sys
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run


PARAGRAPH = qn("w:p")
RUN = qn("w:r")
RANGE_START = qn("w:commentRangeStart")
RANGE_END = qn("w:commentRangeEnd")
ID = qn("w:id")
EXCLUDED_STYLES = {"Title", *(f"Heading{i}" for i in range(1, 10))}


def inline_nodes(element):
    """Walk inline containers such as hyperlinks without entering nested text boxes."""
    for child in element:
        if child.tag in {RUN, RANGE_START, RANGE_END}:
            yield child
        elif child.tag not in {PARAGRAPH, qn("w:del"), qn("w:moveFrom")}:
            yield from inline_nodes(child)


def extract(path):
    if path.suffix.lower() != ".docx":
        raise ValueError("expected a .docx file")
    document = Document(path)
    paragraphs = []
    active = set()
    completed = set()
    ranges = {}
    comments = list(document.comments)
    for comment in comments:
        ranges[str(comment.comment_id)] = []

    for element in document.element.body.iter(PARAGRAPH):
        if any(
            parent.tag in {PARAGRAPH, qn("w:del"), qn("w:moveFrom")}
            for parent in element.iterancestors()
        ):
            continue
        paragraph = Paragraph(element, document)
        text = []
        selected = {}
        for node in inline_nodes(element):
            if node.tag == RANGE_START and node.get(ID) in ranges:
                active.add(node.get(ID))
            elif node.tag == RANGE_END and node.get(ID) in active:
                active.remove(node.get(ID))
                completed.add(node.get(ID))
            elif node.tag == RUN:
                fragment = Run(node, paragraph).text
                text.append(fragment)
                for comment_id in active:
                    selected.setdefault(comment_id, []).append(fragment)

        value = "".join(text)
        style = paragraph.style.style_id
        paragraph_id = None
        if value.strip() and style not in EXCLUDED_STYLES:
            paragraph_id = f"P{len(paragraphs) + 1}"
            paragraphs.append({"id": paragraph_id, "text": value})
        for comment_id, pieces in selected.items():
            excerpt = "".join(pieces)
            if excerpt.strip():
                ranges[comment_id].append((paragraph_id, excerpt))

    result = []
    for comment in comments:
        comment_id = str(comment.comment_id)
        selections = ranges[comment_id] if comment_id in completed else []
        paragraph_ids = [pid for pid, _ in selections if pid is not None]
        result.append({
            "id": comment.comment_id,
            "author": comment.author,
            "text": comment.text,
            "paragraph_ids": paragraph_ids,
            "quoted_text": "\n".join(excerpt for _, excerpt in selections),
            "anchor_status": "anchored" if paragraph_ids else "unanchored",
        })
    return {"paragraphs": paragraphs, "comments": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docx_file", type=Path)
    args = parser.parse_args()
    try:
        result = extract(args.docx_file)
    except (OSError, ValueError, KeyError, BadZipFile, PackageNotFoundError, SyntaxError) as error:
        print(f"Cannot read {args.docx_file.name}: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
