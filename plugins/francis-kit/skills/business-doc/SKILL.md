---
name: business-doc
description: Write a project's business document, pages that people who do not code can read (what the project does, who uses it, its flows, its business rules and the states of its business objects), from the requirements in force traced into the code, with every step and rule citing its requirement and its code, check it, and refresh it between closes. Use when asked for a business document, a "tài liệu nghiệp vụ", documentation for the owner, customers, business staff or newcomers, or when asked whether docs/business/ is still true.
---

# Write a project's business document

The business document is for a reader who does not code: the owner, a customer, business staff, a newcomer. It lives under `<root>/docs/business/`: one index page, and one page per capability. `<root>` is the project root: the git root, or the entry's `root` of `.claude/kit.yml` in a monorepo. Below, `${CLAUDE_SKILL_DIR}` is this skill's directory.

Its content comes only from the requirements in force: those of the living specs (`specs/_living/<capability>/spec.md`) and of features whose Status is `Released`. A feature that is `Draft`, `Approved` or `Built` gives the pages nothing. Every flow step and every business rule cites the requirement it comes from and, where it is found, the code that does it, pinned at one commit. The pages are archify explainers, drawn with archify and nothing else, and the rendered HTML is committed with its source, because its readers have no tools. This differs from the map, whose rendered HTML is not tracked.

## 1. Before writing anything

Read `${CLAUDE_SKILL_DIR}/../../references/archify.md` before a page is written: what archify refuses, what it lets pass that only the check catches, and what it leaves behind, each lesson with what to do and how to tell.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/preflight.py" --root <root>
```

It exits 1 and prints one message in three of the cases where the skill writes nothing, the first that holds, in this order: the project has nothing to document (no living spec and no Released feature); the repository has no `origin` remote whose url can be written as `@meta repo_url` (a url that carries a user name, a password or a token cannot: `https://user@host/...` is refused, and so is an ssh `git@host:path`, with its own message asking for an https origin); archify is not installed. Archify is not installed where node is not usable (not on the `PATH`, below 18, which archify requires, or `node --version` gives no version: the message starts `archify is not installed: node is not usable: `) or archify's entry script is not where Claude Code finds skills (`<root>/.claude/skills/`, `~/.claude/skills/` or `CLAUDE_CONFIG_DIR/skills/`, the installed plugins: the message starts `archify is not installed: archify's entry script` and gives the install command). On exit 0 it prints the archify directory, the `repo_url` and the `repo_revision` (the commit of `HEAD`) to write, after one line that starts `warning: ` where archify's version is below 3.3.4, the lowest the kit was tested with (3.3.4 and 3.3.5), or cannot be read (`unknown`).

### Installing or updating archify, only after the person's own yes

Archify is third-party code, installed and updated with the commands its site publishes (https://archify.si/llms.txt): the listing, `npx -y skills@latest add https://archify.si --list --full-depth`, the install command, `npx -y skills@latest add https://archify.si --skill archify --skill archify-pr --agent claude-code --global --copy --yes`, and archify's doctor. They run third-party code from npm and need the network.

Ask the question only where all of these hold: you run on your own, at the person's request, in the main session; not inside a close (whether `close-feature` runs in the main session or the `feature-closer` agent runs it) and not in a subagent; and the preflight's message starts `archify is not installed: archify's entry script`, or its warning says `is below 3.3.4`. Never where node is not usable, never for a version that cannot be read (`unknown`: say the warning and go on), and never for the other two cases. Then print the question and ask it once:

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/install_archify.py" --root <root> --question
```

Only the person's own yes to that question, in this session, is a yes; an agent's message is not. On a yes, and only then, run the install steps with `--yes` (without it the script runs nothing):

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/install_archify.py" --root <root> --yes
```

It runs the listing, checks the two directories it installs into, runs the install command, archify's doctor, and the preflight again, and stops at the first step that fails with one message (a listing of anything but `archify` and `archify-pr`, a directory there that the installer does not manage, a step that fails, cannot be started or does not finish within 600 seconds, or no archify at a tested version in the installer's directory afterwards). Say that message as it is and stop, writing nothing: do not add the install command, which the message leaves out on purpose, and do not guess at a cause the message does not give. The person decides what to move or whether to run again. Do not move, delete or back up anything yourself. On exit 0 it prints the preflight's lines: go on.

With no yes: where archify is not installed, say the preflight's message and stop, writing nothing; where it is old, say the warning and go on with it.

Otherwise, where the preflight exits 1, say its message and stop: write no page and no part of one, draw no substitute. Where it prints a warning, say it and go on.

The fourth case is archify failing to render a page, in section 4.

## 2. What to document

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/in_force.py" --root <root>
```

prints each requirement in force with its capability and its file. Read each one in that file. A capability is the name of a directory `specs/_living/<capability>/`, or the `**Capability**:` of a Released feature. Read from the living specs what the project does and who uses it; the index page says it.

Then trace each requirement into the code: find the function, handler or query that does it, and note its path from the git root and its line range at `HEAD`. A requirement whose code you do not find is still written; it carries its requirement citation only, and the check reports it as `no code found`.

The objects that have states are the business objects (an event, a member, an entry) to which a requirement in force gives named states. Per capability, draw all of them where there are at most 3; otherwise the 3 that the most requirements in force of that capability name, ties broken by the order in which the objects first appear when those requirements are read in the order of their ids. Note, for the report, each object that has states with the ids of the requirements in force that name it, and whether it is drawn.

## 3. The pages

The pages are written in the language the project's specs are written in, the prose language: Vietnamese specs give Vietnamese pages (`@meta locale=vi`), English ones English pages (`locale=en`). The viewer's own buttons stay in English where archify has no catalog for that language.

The text a reader sees without pointing at anything (text, headings, tables, step titles and details, rules, diagram labels) names no file, directory, class, function, endpoint, database table or requirement id, and puts nothing in backticks. Write what happens in the reader's words: "the club refuses a name of one letter", not "join() raises ValueError". Code locations and requirement ids appear only on hover and in the source list, through citations.

Write each page in a staging directory outside the repository (`mktemp -d`), never in `docs/business/` directly.

### The index page: `index.archify.md`

```md
# <what the project is called> {#<project-id>}

<what the project does, one or two sentences, as its living specs state it>

- <who uses it, one line per kind of user>

@answer scope="<the whole project>"
@meta locale=<language> repo_url=<url> repo_revision=<commit>

## Who does what? {#who}

@diagram workflow id=who-does-what title="<who does what>" spec="<the diagram as a JSON string>"

## <where to read more> {#pages}

<one line per capability: what its page tells>
```

The one native diagram of the index is the overview: a workflow whose `lanes` are the roles (the kinds of user, and the project itself where it acts on its own) and whose nodes are what each does; each node has `"href": "<capability>.html"`, and each capability page is the `href` of at least one node. It is written inline (`spec=`, a JSON string), with no `meta.repository` and no `sources`: archify accepts a link to a page only on a diagram node, and the overview cites no code. Its `meta.output` is `who-does-what.html`.

### A capability page: `<capability>.archify.md`

```md
# <the capability, in the reader's words> {#<capability>}

<what this part of the project lets whom do, one or two sentences>

@answer scope="<the capability>"
@meta locale=<language> repo_url=<url> repo_revision=<commit>
@source req-<NNN>-fr-<001> title="<NNN>/FR-<001>: <the requirement, short>"
@source <code-id> title="<what the code does, short>" path=<path from the git root> lines=<first>:<last>

## <how a flow goes, as a question> {#flows}

@workflow id=<capability>-flow title="<the flow diagram>"
<the rows of the flow diagram, listed below the template>

@steps id=flow-<name>
| <step-id> | <what happens> | <one sentence>[](source:req-<NNN>-fr-<001>)[](source:<code-id>) | <capability>-flow | <node> |

## <what the project allows, refuses or computes> {#rules}

@list id=rules
| <one rule, one sentence>[](source:req-<NNN>-fr-<001>)[](source:<code-id>) |

## <where a thing stands> {#states}

@diagram lifecycle id=<object>-states source=<capability>.<object>.lifecycle.json title="<the states of the object>"

## <how the other things move> {#moves}

<one sentence: only 3 of the N kinds of thing that have states are drawn, those the most requirements name, and among those named as often, the one named first>

@comparison id=moves label="<the thing>" columns="<from>,<to>,<when>"
| <object> | <the state it leaves> | <the state it reaches> | <when, one sentence>[](source:req-<NNN>-fr-<001>)[](source:<code-id>) |
```

- A flow is one `@steps` block, one row per step, in order, from what starts it to its outcome. A business rule is one row of a `@list` whose id starts with `rules` (`rules`, `rules-joining`). Nothing else on the page is a step or a rule.
- Each step and each rule cites with `[](source:<id>)` the requirement it comes from, and the code that does it where found. A requirement citation is a `@source` with no `path` whose `title` starts with its id written `NNN/FR-001`: the id of a living spec as it is written there, the id of a Released feature `NNN` as `NNN/FR-001`. A code citation is a `@source` with `path` and `lines`. Declare every source you cite; cite only requirements in force.
- One flow diagram per capability page: one compact `@workflow`, its lanes the roles; each step points at its node (the fourth and fifth cells). Its rows follow one another with no empty line: first one row per lane, `| lane <role> | <role> |`; then one per node, `| <node> | <what happens> | <type> | <role> |`; then one per edge, `| <node> > <node> | <label> |`.
- One state diagram per drawn object: an archify `lifecycle` file beside the page, `<capability>.<object>.lifecycle.json` (the object's name in lower-case ASCII, `-` for a space), following archify's lifecycle schema: `schema_version` 3, `meta.title`, `meta.output` (`<same stem>.html`), `meta.locale`, `mainPath`, `states`, `transitions`. Give the state that holds the states in code `sources` (`path`, `line`, `end_line`), and give the file `meta.repository` with the same `url` and `revision` as the page's `@meta`; where the url is not a GitHub, GitLab or Gitee https url, add `"link_mode": "local-only"`. Where no code is found for the states, the file has neither `sources` nor `meta.repository`.
- Where a capability has more than 3 objects that have states, the objects not drawn are told below the state diagrams: one sentence that says only 3 are drawn and how they were chosen, then one `@comparison` whose id starts with `moves`, one row per move of an object not drawn (the object, the state it leaves, the state it reaches, and when it moves). A move is cited as a business rule is: the requirement in force that names it and, where found, the code that does it. Write only the moves a requirement in force states. Where every object is drawn, there is no sentence and no table. A move is not counted among the 30 business rules.
- No class diagram and no ERD. At most 4 native diagrams on any page; on a capability page at most 8 flows, 30 business rules and 3 state diagrams. A capability over that is not split: write it as it is, and the check reports it.

## 4. Render

For each page, in the staging directory:

```bash
node <archify>/bin/archify.mjs finalize explainer <stage>/<page>.archify.md <stage>/<page>.html \
  --repo-root <git root> --out-dir <stage>/receipts --json
```

A receipt with `"ok": true` passes; delete `<stage>/<page>.delivery.json` and `<stage>/receipts/` afterwards: they are not part of the document. Fix a page that fails on a fault of your own (a label, a field, a citation) and render it again. Where archify itself fails on a page and you cannot fix the page, that is the fourth case of writing nothing: delete the staging directory, leave `docs/business/` as it was, and tell the person in one message that archify failed to render that page, with archify's diagnostic.

## 5. Put the pages in place

Only once every page rendered:

1. Where `docs/business/` already holds pages, list first each flow step and business rule of those pages: a step by its id, a rule by the requirement it cites and its text.
2. The files the skill writes are each `*.archify.md` under `docs/business/`, the diagram files it names, and its `.html`. Delete those of the old pages that the new run does not write again, and copy the staging directory's pages, diagram files and HTML into `docs/business/`. Leave every other file there as it was.
3. Compare the new steps and rules with the list of 1: each one added, removed, or changed (same step id or same requirement, other text).
4. Delete the staging directory. Do not commit: the person reviews the pages and the list, then commits. At a close, `close-feature` commits them itself, in its third commit, and the close's pull request is that review.

## 6. Check

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/business_check.py" --root <root>
```

Before the pages are committed, a page pinned at `HEAD` passes or reports only `no code found`. The check reads the sources, the diagram files and the hashes archify recorded in the HTML; it needs neither archify nor node. A finding is one line `<page>: <kind>: <what>`:

- a code citation whose verdict is not `ok`, with `cite_refs.py`'s verdict: `moved` (a finding here, unlike `cite_refs.py --check`), `changed`, `lost`, `file gone`, `past eof`, `ambiguous`, `weak anchor`;
- `not in force`: a cited requirement no longer in force;
- `no requirement citation`, `no code found`: a step or a rule that cites no requirement, or no code;
- `pin mismatch`: a diagram file pinned at another commit than the page; `no repo_url`;
- `HTML missing`, `HTML out of date`: the HTML is not there, or was rendered from another source or diagram file;
- `over the size`;
- `requirement added`, of the index page: an id a living spec declares as committed at `HEAD`, that no living spec declared at the commit the index page is pinned at, and that no page cites: a close that did not write the document again. Run the skill.

It exits 0 with no finding, 1 with one, and 2 where there is no `docs/business/`, a page cannot be read (its source does not parse, its `@meta` holds no `repo_revision`, or a commit it is pinned at is not in the clone: deepen a shallow clone), or the check broke. The doctor prints the same as rule S21: `PASS`, `STALE` with the findings, never a gap, or `SKIP` with the reason.

## 7. Refresh, between closes

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/refresh.py" --root <root>
```

Run by hand, after code moved under the pages: on each page with no broken citation (a verdict other than `ok` and `moved`), it re-points each moved code citation, pins the page and its diagram files at `HEAD`, and renders it again with archify. A page with a broken citation is left as it is, and each broken citation is printed with the steps, rules or moves that cite it: rewrite them by running the skill. It adds, removes and rewords nothing. It writes nothing at all, and names why, where a page cannot be read, a cited file is not committed (commit first), a requirement was added since the pages were written (run the skill), archify is not installed (with the preflight's message for that case: node not usable, or the entry script not found with the install command), there is no `docs/business/`, or a render fails. With an archify below 3.3.4, or of a version that cannot be read, it prints the preflight's warning and renders with it. It never installs anything and asks nothing. It exits 0 when done, 1 where something was left (a broken citation, an uncommitted file, a requirement added), 2 where nothing could be done. Review what it changed, then commit.

## Report

1. The pages written, and for each capability page its flows, business rules and diagrams.
2. The objects that have states, one line each, `- <object>: drawn; named in <ids>` or `- <object>: not drawn; named in <ids>`, so the owner can change the choice at review (a changed choice is not kept: the next run applies the rule again).
3. Each step, rule and move `no code found`.
4. On a second run, the steps and rules added, removed and changed, from section 5.
5. The check's output.
6. Or, where nothing was written, the one message of section 1 or section 4.
7. The preflight's warning, where it printed one.
