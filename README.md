# Feedback Triage

When I revise an essay, feedback comes from several places at once: a professor's comments in Google Docs or Word, classmates in a writing workshop, and whatever an AI chat said when I pasted the draft in. Read as separate lists, they hide the two things I most need to see:

- **where two readers want incompatible changes to the same paragraph**, and
- **where someone is re-suggesting a change I already rejected in an earlier round.**

Feedback Triage puts every actionable suggestion under the paragraph it targets, sets real conflicts side by side, and brings back my earlier rejection reasons. I make the decisions; the tool only organizes.

![Two conflicting suggestions on the same paragraph](docs/conflict.png)

![A suggestion I rejected last round, shown with my original reason](docs/history.png)

## How it works

Feedback Triage is a [Claude skill](feedback-triage/SKILL.md): Claude follows the instructions in `SKILL.md` and calls two small Python scripts.

1. **Read.** `scripts/extract_docx.py` pulls paragraphs and Word comments (text, author, the quoted passage, and which paragraph it is anchored to, including comments in tables) out of a `.docx` as JSON. Pasted text from peers or AI chats is read directly.
2. **Organize.** Claude splits feedback into separately decidable suggestions, files each one under a paragraph, and marks a conflict only when following both suggestions as written is impossible. Feedback it cannot place goes in an *Unanchored* group instead of being guessed. If an earlier round's decision file is supplied, repeated suggestions get a history note with my original reason.
3. **Decide.** `scripts/render_triage.py` validates the result (unique IDs, reciprocal conflict links, known paragraphs) and writes a Markdown checklist plus an offline HTML panel. I pick Accept / Reject / Adapt for each item, add a reason, and export. That export is the history file for the next round.

## Demo

`examples/demo/` uses a **fictional** essay and fictional reviewers:

| Input | What it contains |
|---|---|
| `input/draft2_prof_comments.docx` | Draft 2 with three Word comments from "Prof. Reyes" |
| `input/peer_maya.txt` | A classmate's pasted message |
| `input/ai_claude_chat.txt` | Four points from an AI chat |
| `input/round1_decisions.md` | My exported decisions from round 1 |

Result (`output/triage.html`): 9 suggestions across 5 paragraphs; 2 conflicts (cut vs. expand the opening story; keep the last line vs. add a call to action); 1 suggestion matched to a round-1 rejection; 1 comment about a "train station" that no longer exists in the draft, kept as Unanchored; 1 compliment not listed as an action.

Run the scripts yourself:

```bash
pip install python-docx==1.2.0
python feedback-triage/scripts/extract_docx.py examples/demo/input/draft2_prof_comments.docx
python feedback-triage/scripts/render_triage.py examples/demo/triage.json out/ --word examples/demo/input/draft2_prof_comments.docx
```

Set `"lang": "en"` or `"zh"` in the working JSON to choose the panel language.

The demo organization was prepared with AI assistance following the skill instructions. The Python extraction and rendering steps are reproducible from the included files.

## Real editing example

[Selected Clerk editing history](examples/clerk/selected-feedback.md) shows three editorial comments and the author's recorded responses from the Karen Hao article, “A Bicycle, Not a Rocket: Karen Hao Questions AI’s Race to Scale.” The comments concern an industry term, supporting numbers, and an original reporting source. Editors are anonymized and their comments and the author’s replies are paraphrased. Short passage excerpts come from the supplied revised draft.

This is a retrospective organization of selected feedback, with historical responses shown beside the relevant passage and current decisions left blank. It demonstrates locating feedback and preserving context. The selection contains no conflicting or repeated suggestions. The original draft file and private comment thread are not included.

[Download the case panel](examples/clerk/output/triage.html) and open it in a browser. The structured input is [triage.json](examples/clerk/triage.json). Reproduce the panel with:

```bash
python feedback-triage/scripts/render_triage.py examples/clerk/triage.json out/clerk --text-only
```

## Current limits

- This is a working prototype, tested on small demo sets, not yet on long papers.
- Google Docs comments come in by exporting the doc as `.docx`; there is no direct Google Docs connection yet.
- Word tracked changes and comment replies are not read.
- The organizing step depends on the model following the instructions; the renderer checks structure and accounts for original Word comment IDs supplied with `--word`, but nothing can automatically prove every free-text suggestion was captured.

## Next

Direct Google Docs input, and testing on full-length essays with real multi-round feedback.
