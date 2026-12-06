"""Build a read-only draft review and an editable, offline decision panel."""
import argparse
from html import escape
import json
from pathlib import Path
import re


def verify(data):
    paragraphs, issues = data["paragraphs"], data["issues"]
    ids = [item["id"] for item in issues]
    if any(not re.fullmatch(r"I[0-9]+", key) for key in ids) or len(set(ids)) != len(ids):
        raise ValueError("Issue IDs must be unique, like I01")
    by_id = {item["id"]: item for item in issues}
    for item in issues:
        if item["paragraph"] not in paragraphs and item["paragraph"] != "Unanchored":
            raise ValueError("Unknown paragraph")
        if not item["source"].strip() or not item["feedback"].strip():
            raise ValueError("Missing source or feedback")
        if item["type"] not in {"structure", "style", "evidence", "argument"}:
            raise ValueError("Unknown suggestion type")
        for other in item["conflicts"]:
            if other == item["id"] or other not in by_id or item["id"] not in by_id[other]["conflicts"]:
                raise ValueError("Conflict links must be reciprocal")


STRINGS = {
    "zh": {"none": "未找到修改建议。", "no_conflict": "无", "conflict": "与 {} 冲突", "history": "历史", "related": "相关",
           "decision": "决定", "pending": "待定", "accept": "采纳", "reject": "拒绝", "adapt": "调整", "reason": "理由（可选）",
           "save": "导出决定（Markdown）", "hint": "填写后请导出，下一轮可把导出的文件交给 Claude。",
           "dirty": "有修改待导出。", "saved": "已请求下载。请保留导出的文件。"},
    "en": {"none": "No suggestions found.", "no_conflict": "none", "conflict": "Conflicts with {}", "history": "History", "related": "Related",
           "decision": "Decision", "pending": "Pending", "accept": "Accept", "reject": "Reject", "adapt": "Adapt", "reason": "Reason (optional)",
           "save": "Export decisions (Markdown)", "hint": "Record your decisions, then export. Attach the export to the next round.",
           "dirty": "Unsaved changes. Export to keep them.", "saved": "Download requested. Keep the exported file."},
}


def word_coverage(data, paths):
    from zipfile import BadZipFile
    expected, warnings = set(), []
    names = set()
    for path in paths:
        if path.name in names:
            raise ValueError("Word inputs need distinct filenames: " + path.name)
        names.add(path.name)
        from zipfile import ZipFile
        from xml.etree import ElementTree
        try:
            with ZipFile(path) as archive:
                if "word/comments.xml" in archive.namelist():
                    root = ElementTree.fromstring(archive.read("word/comments.xml"))
                    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                    expected.update(f"{path.name}#{comment.attrib[namespace + 'id']}" for comment in root.findall(namespace + "comment"))
        except (OSError, ValueError, KeyError, BadZipFile, ElementTree.ParseError):
            warnings.append("Cannot verify Word file: " + path.name)
    referenced = {ref for issue in data["issues"] for ref in issue.get("word_refs", [])}
    excluded = data.get("excluded_word_comments", {})
    for ref, reason in excluded.items():
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Provide an exclusion reason for " + ref)
    accounted = referenced | set(excluded)
    warnings.extend("Unaccounted Word comment: " + ref for ref in sorted(expected - accounted))
    warnings.extend("Unverified reference: " + ref for ref in sorted(accounted - expected))
    warnings.extend("Both included and excluded: " + ref for ref in sorted(referenced & set(excluded)))
    return warnings, [f"Excluded with reason: {ref} · {reason}" for ref, reason in excluded.items()]


def render(data, destination, word_paths=None):
    verify(data)
    lang = data.get("lang", "zh") if data.get("lang") in STRINGS else "zh"
    t = STRINGS[lang]
    title = data["title"]
    note = data.get("limitations", "")
    md = [f"# Feedback Triage · {title}", note]
    warnings, exclusions = word_coverage(data, word_paths or [])
    if word_paths is None:
        warnings.append("Word comment coverage was not checked: no source list supplied.")
    decision_blocks = {}
    html = [f"<h1>{escape(title)}</h1>", f"<p>{escape(note)}</p>" if note else ""]
    for warning in warnings:
        md.append("Warning: " + warning)
        html.append(f'<p role="alert" style="color:#a12020;font-weight:600">{escape(warning)}</p>')
    for exclusion in exclusions:
        md.append(exclusion)
        html.append(f'<p>{escape(exclusion)}</p>')
    if not data["issues"]:
        md.append(t["none"])
        html.append(f"<p>{t['none']}</p>")
    for pid, quote in [*data["paragraphs"].items(), ("Unanchored", "")]:
        group = [i for i in data["issues"] if i["paragraph"] == pid]
        if not group:
            continue
        md.append(f"## {pid}")
        html.append(f"<section><h2>{escape(pid)}</h2>")
        if quote:
            md.append(quote)
            html.append(f"<blockquote>{escape(quote)}</blockquote>")
        html.append('<div class="grid">')
        for issue in group:
            ident, source, kind, feedback = [issue[k] for k in ("id", "source", "type", "feedback")]
            links = ", ".join(issue["conflicts"]) or t["no_conflict"]
            details = [f"### {ident}", f"- Source: {source}", f"- Type: {kind}", f"- Feedback: {feedback}", f"- Conflict: {links}"]
            css = "conflict" if issue["conflicts"] else ""
            html.append(f'<article data-issue="{ident}" class="{css}"><div class="head"><strong>{ident} · {escape(source)}</strong><span class="type">{escape(kind)}</span></div>')
            if issue["conflicts"]:
                html.append(f'<p class="flag">{escape(t["conflict"].format(links))}</p>')
            html.append(f'<p>{escape(feedback)}</p>')
            for key in ("history", "related"):
                if issue.get(key):
                    details.append(f"- {key.title()}: {issue[key]}")
                    html.append(f'<p class="{key}"><b>{t[key]}</b> {escape(issue[key])}</p>')
            details.append("- Decision:")
            decision_blocks[len(md)] = ident
            md.append("\n".join(details))
            html.append(f'<label>{t["decision"]} <select aria-label="{ident} {t["decision"]}"><option value="">{t["pending"]}</option><option value="accept">{t["accept"]}</option><option value="reject">{t["reject"]}</option><option value="adapt">{t["adapt"]}</option></select></label><label>{t["reason"]}<textarea rows="2" aria-label="{ident} {t["reason"]}"></textarea></label></article>')
        html.append("</div></section>")
    markdown = "\n\n".join(x for x in md if x) + "\n"
    layout = (Path(__file__).parent.parent/"assets"/"panel.html").read_text(encoding="utf-8")
    for key in ("save", "hint", "dirty", "saved"):
        layout = layout.replace("{{" + key + "}}", escape(t[key]))
    layout = layout.replace("{{lang}}", lang)
    html_text = layout.replace("<!--DOCUMENT-->", "".join(html)).replace("<!--SOURCE_MD-->", escape(json.dumps({"blocks": md, "decisions": decision_blocks}, ensure_ascii=False)), 1)
    destination.mkdir(parents=True, exist_ok=True)
    (destination/"triage.md").write_text(markdown, encoding="utf-8")
    (destination/"triage.html").write_text(html_text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output_dir", type=Path)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--word", type=Path, action="append")
    inputs.add_argument("--text-only", action="store_true")
    args = parser.parse_args()
    render(json.loads(args.input.read_text(encoding="utf-8")), args.output_dir, [] if args.text_only else args.word)
