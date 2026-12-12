# What was learned about archify

The `business-doc` skill reads this before it writes a page. Each lesson was met while building the business document (specs 036 and 039) or in its first pilot on a project (2026-12-11), with archify 3.3.4 and 3.3.5, the versions the kit was tested with. Archify is installed and updated with the command its site publishes (https://archify.si/llms.txt), which `business-doc/scripts/preflight.py` prints; see the skill's section 1.

## archify-lesson-01: a repository citation is a range

A repository `@source` takes `lines=start:end` only: a single `lines=N` is refused with "Repository lines require start:end."

What to do: write one line as a range of one line, `lines=11:11`.
How to tell: `archify finalize` fails, its receipt's diagnostic saying `Repository lines require start:end`.

## archify-lesson-02: one argument once

Archify refuses a directive that gives the same argument twice, with "Duplicate arguments would discard authored content." A `lines=` written inside a quoted value, such as a title, is part of that value and is not an argument: archify 3.3.4 and 3.3.5 render a title quoting `lines=3:4` with `"ok": true`.

What to do: give each argument once; a tool that rewrites `lines=` or `repo_revision=` reads the arguments as archify does, quotes included, and changes only the unquoted value (`refresh.py` does).
How to tell: the receipt's diagnostic `Duplicate arguments would discard authored content`, on a directive where an argument appears twice outside quotes.

## archify-lesson-03: rendering is not a citation check

`archify finalize` accepts a `@source` range past the end of its file.

What to do: run the check (`business_check.py`) after rendering, and `cite_refs.py --check` for a diagram file; never take a render that passed for citations that hold.
How to tell: the check's or `cite_refs.py`'s verdict `past eof` on a citation of a page that rendered.

## archify-lesson-04: a weak anchor

A range whose first line is short and found once in its file (as `/**`) gets the verdict `weak anchor`: its anchor is under the 6 characters `cite_refs.py` needs (`_MIN_ANCHOR_CHARS`).

What to do: start a range on a distinctive line, the function's or the class's own line rather than a comment opener or a brace.
How to tell: the verdict `weak anchor` from the check or `cite_refs.py`, on a range whose first line is under `_MIN_ANCHOR_CHARS` characters once stripped.

## archify-lesson-05: four native diagrams a page

A page holds at most 4 native diagrams; archify does not enforce it (036, Why).

What to do: keep each page to 4 native diagrams; on a capability page, at most 8 flows, 30 business rules and 3 state diagrams, the moves not counted.
How to tell: the check's finding `over the size`; archify renders the page anyway.

## archify-lesson-06: a link to another page goes on a diagram node

A link from a page to another page goes on a diagram node: `"href"` on the node, or its `drilldowns`; a diagram file also takes `meta.parentHref`, the link back to its parent. The page's text takes no relative link: a Markdown link there points to an absolute http(s) url, or inside the page (`source:`, `block:`, `node:`, `route:`, `typical:`), and a link to `other.html` is refused at `finalize`.

What to do: link the overview's nodes to the capability pages with `"href"` on each node of the `@diagram workflow` spec; in the page's text, write only absolute http(s) links.
How to tell: `finalize` fails on a page whose text links to a relative `.html`, with `explainer/inline-target`: "Use a nonempty label and an HTTP(S), source, block, node, route or typical destination."

## archify-lesson-07: Vietnamese pages warn

On a page in Vietnamese (`locale=vi`), archify's English sentence-length check warns.

What to do: nothing: these are warnings only; keep the sentences as the project's language writes them.
How to tell: the receipt holds warnings about sentence length and `"ok": true` on a page with `@meta locale=vi`.

## archify-lesson-08: local-only links

Where the repository url is not a GitHub, GitLab or Gitee https url, a diagram file's `meta.repository` needs `"link_mode": "local-only"`; archify derives it by itself for an explainer's `@source`.

What to do: write `"link_mode": "local-only"` in each lifecycle file's `meta.repository` of such a project; nothing on the page's `@meta`.
How to tell: `finalize` fails on the lifecycle file of a project whose url is such as `https://example.invalid/club.git`, with `repository-evidence/links-unsupported`: "Web source links require a canonical GitHub, Gitee, or GitLab HTTPS repository URL.", until `meta.repository` holds `"link_mode": "local-only"`.

## archify-lesson-09: no separate HTML of a child diagram

The `meta.output` names of inline diagrams and of lifecycle files give no separate HTML file: the diagrams are inside the page's HTML.

What to do: write `meta.output` as the schema asks, `<same stem>.html`, and expect only `<page>.html`.
How to tell: after `finalize`, the staging directory holds one `.html` per page and none per `meta.output`.

## archify-lesson-10: what finalize leaves behind

`finalize` leaves `<page>.delivery.json` and `receipts/` beside the page.

What to do: delete them after the run; they are not part of the business document.
How to tell: a `.delivery.json` or a `receipts/` directory in the staging directory or in `docs/business/`.

## archify-lesson-11: what the HTML holds

The rendered HTML is 0.6 to 1.6 MB a page (the pilot's four pages on 2026-12-11: 614 KB, 1.22 MB, 1.32 MB and 1.59 MB). It embeds gzip and base64 blobs, so a text scan of the HTML does not see inside them. It records `sourceSha256`, the hash of its source, and for each diagram file a `sha256` in a dependency whose `kind` is `diagram-spec`, which the check compares with the working tree (`business_check.py`, `judge_html`); archify's `specSha256` is kept per child diagram and the check does not read it.

What to do: commit the HTML with its source; scan the sources, not the HTML, for words that must not appear; render again after any change to a source or a diagram file.
How to tell: the check's `HTML out of date` where `sourceSha256` or a `diagram-spec` hash is not that of the file in the working tree.

## archify-lesson-12: a backup inside the skills directory

A backup of an archify directory left inside the skills directory is loaded by Claude Code as a second skill.

What to do: move a backup outside the skills directory (`~/.claude/skills`, or `CLAUDE_CONFIG_DIR/skills`), never beside `archify/`.
How to tell: two archify skills in Claude Code's list of skills, one from the backup's directory.

## archify-lesson-13: a copy made by hand over a managed install

Archify copied by hand over a directory that the installer's lock names is not detected: the lock records no version and no hash of archify's files (lesson 14), so the skill counts the directory as managed and the install goes over it.

What to do: install and update only with the install command; to keep a version copied by hand, move it outside the skills directory first.
How to tell: not from the lock, which records no version: compare the directory's files with a fresh install made into an empty home (`CLAUDE_CONFIG_DIR` and `XDG_STATE_HOME` set to empty directories); a file that differs was changed by hand.

## archify-lesson-14: what the lock says

The installer writes `"skillFolderHash": ""` in its lock for every skill it installs globally from a well-known source, as archify.si is (skills 1.10.1, `globalWellKnownLockEntry`), so the lock tells which skills the installer manages, not whether their files are still what it installed.

What to do: read the lock for which skills are managed only; read archify's version from its `package.json` and `skill-release.json`, as the preflight does.
How to tell: `"skillFolderHash": ""` and `"sourceType": "well-known"` in the lock's entry of `archify`.
