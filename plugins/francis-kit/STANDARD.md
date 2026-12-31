# The francis-kit standard

One layout and three conventions for every project. A project conforms to this; the kit does not adapt to a project. `kit_doctor.py` checks every rule below by its id.

Where a project cannot conform yet, the gap is listed under `deviations` in `.claude/kit.yml` with the step that removes it. A listed deviation is debt, not a variant. A deviation on a rule that names things (S04 to S09, S11) lists exactly the names it covers under `features:`; one on S18 lists the paths and commands the doctor reports under `names:`; one on S19 lists there the `test` entries no step runs. A name the doctor reports that is not listed is a gap, and so is a listed name that conforms now, so the list only shrinks. A rule that names things (S04 to S09, S11, S18, S19) may have several entries, each with its own reason, fix and names; a name held by two entries is a gap of S01. S01 and S20 cannot be a deviation: S20 judges only commits not yet merged, and each of its findings is cleared before the merge.

## Layout

Paths are from the project root (the git root, or the entry's `root` in a monorepo). `.claude/` is always at the git root.

```
CLAUDE.md                            short: hazards, rules, where to read next
.claude/kit.yml                      facts about this project, nothing else
.claude/settings.json                registers the kit
.claude/skills/<domain>/SKILL.md     home of the rules for one domain
.specify/memory/constitution.md      non-negotiable principles
specs/NNN-slug/spec.md               one directory per feature
specs/NNN-slug/plan.md  tasks.md     written after approval, required from Built on
specs/NNN-slug/history.md            what happened: incidents, measurements, dates
docs/history.md                      the same, for code no feature owns
specs/_living/<capability>/spec.md   what the system does today
docs/ARCHITECTURE.md                 the map, 200 lines at most
docs/VOICE.md                        how the product talks to its user (when it has an interface)
docs/DESIGN.md                       the design direction and one frame per kind of page (same)
docs/OWED.md                         what is put off on purpose, one file for each project, made when its first line is needed
docs/diagrams/map.refs.json          anchored citations for the map
docs/diagrams/schema.json            the database, built from the migrations (when the entry has a `schema`)
docs/diagrams/erd/                   its pictures: the plan, `pictures.yml`, and a JSON file for each, written by a script
docs/business/                       the business document: pages for readers who do not code, with their HTML
.github/workflows/kit-gate.yml       runs the checks below on pull requests
.githooks/pre-push                   or runs them at each push, under gate: hook
```

## Conventions

1. **Status.** `spec.md` carries the line `**Status**: <value>`, alone on its line, with one of `Draft`, `Approved`, `Built`, `Released`, `Closed`, in English. Two more values end a feature outside that sequence: `Superseded` and `Dropped`. Anything else worth keeping (a commit, "superseded by 035") goes on a `**Status note**:` line below it.
   Who moves it: the author writes `Draft`; only a person sets `Approved`; the session that finishes the tasks sets `Built`; whoever merges the release sets `Released`; `feature-closer` sets `Closed`; a person sets `Superseded` or `Dropped`. Nothing is built from a `Draft`. A fix moves no Status.
   A person sets `Approved` by writing the line, or by answering yes to the one question in which a session names the feature, its number of requirements and that no open question is left; the session then writes the line and adds under Decisions who approved and on which date. A go-ahead given before that question is not an approval, and a subagent never writes the line.
   That question also shows the risky rules the session marked, each with its worked examples (`write-spec`, "Rules for a requirement"), or says that there is none.
   A feature's Draft is committed before the approval question is asked; it need not be pushed.
   The text of a requirement or a success criterion in the `spec.md` of a feature that is `Approved`, `Built` or `Released` changes only after a person answers yes to one question that quotes its old text and its new text. A `Closed` spec is left to "After a feature is closed". A requirement that a later feature changes under its `## Modified` is approved by that feature's own approval question.
   A worked example is part of the text of its requirement wherever that text stands, the living spec included: it changes only after the yes a changed requirement needs.
   After that yes, the session adds under that spec's Decisions one line that names each changed id as `NNN/FR-001` or `NNN/SC-001` and the date of the person's yes written `YYYY-MM-DD`. S20 (the spec history) counts that line by the commit that adds it, in the same pull request, not by its date.
   A requirement is added to the `spec.md` of a feature that is `Approved`, `Built` or `Released` only after a person answers yes to a question that quotes its text, several in one question where there are several. It is then listed under `## Added` and recorded under Decisions as a changed one is.
   A visible rule (`write-spec`, "Rules for a requirement": an order, a tie, what is left out, a default, a limit, a rounding that a person meets) found after the approval, while the plan is written or the code is built, is put to the owner as such a requirement. It does not stand in `plan.md` or in the code alone.
2. **Ticket.** `spec.md` carries the line `**Ticket**: <id>`. `none` is allowed while the feature is a `Draft`. A project whose `tracker.type` is `none` needs no Ticket line at all. From `Approved` on, in a project with a tracker, the id matches `tracker.id_pattern`.
3. **Tasks.** `tasks.md` uses `- [ ]` and `- [x]`. A `Released` or `Closed` feature has no open task.

**Ids are for machines, words are for people.** A rule (`S07`), a requirement (`005/FR-003`) or a task (`T012`) named to a person carries what it says the first time it appears: `S07 (the Status line)`. The doctor prints its rules that way.

**Branches.** Nothing is committed on, or pushed to, a branch listed in `release.deploy_branches`; work reaches it through a pull request to `release.pr_target`. Where that target is itself a deploy branch, merging is releasing, and the merge is the owner's. A hotfix (`references/hotfix.md`) is the exception: where merging into `release.pr_target` deploys, the yes of the owner or the deputy covers that merge too; where `release.pr_target` holds unreleased work, it may reach a deploy branch by a pull request of its own cut from the released code, never by a direct push, merged on the same yes; for a rollback with neither within reach, the merge is made without one. Skills and agents repeat the first half as a reminder; this paragraph is the rule.

Requirement ids (`FR-001`, `SC-001`) are numbered per feature. Outside its own spec a requirement is cited as `NNN/FR-001`.
An id is `FR-` or `SC-`, an optional capital letter, digits, any number of `.` and digits, and an optional suffix of one lower-case letter (`FR-152b`). A suffixed id is a requirement of its own, cited as `NNN/FR-152b`. The commit hook names ids in their order: `FR-` before `SC-`, then by the letter, the integers and the suffix, none first: `FR-152` < `FR-152a` < `FR-152b` < `FR-153`.
A line declares its first id only when a marker stands before it: a list marker (`- `, `* `, `1. `), a heading marker (`#` to `######`), a table bar (`|`) or `**` at the start of the line, with blanks or `**` allowed between the marker and the id. A line with no marker before the id, a paragraph or a continuation line that opens with it, declares nothing.

### Citing a requirement

- In code and tests the citation is `NNN/FR-001`, on one line, with no prose around it that retells the requirement.
- A test names the requirement it proves. Production code names one only on the class or function that enforces a business rule, never line by line.
- Each worked example has a test that cites its requirement and holds the example's own values, given and expected.
- Where the code gives another value than an approved example, the code is corrected and the example stays. The owner is asked only where the example itself is in doubt.
- A requirement keeps its id for life. When a later feature changes it, the living spec keeps the original `NNN/FR-001`, carries the new text, and lists the later feature as a further origin.
- `spec_refs.py --check` counts citations that lead to no single requirement and fails when the count rises above the recorded baseline; a citation in the standard form that points at nothing always fails. A requirement no test cites is listed as a warning, and a file that cites one and was not read is named.

### After a feature is closed

A `Closed` feature is a record. In its `spec.md` only the Status lines change; its `tasks.md` gains lines under `## Fixes` and nothing else; `history.md` may grow. What the system does now is edited in `specs/_living/`. A feature written after this rule records what it changes under `## Added`, `## Modified` and `## Removed`, so that closing it is a merge and not a rewrite. Earlier features are not rewritten to fit.

`specs/INDEX.md` is generated by `spec_index.py`; nobody edits it.

An agent drafts a spec only when asked to and where the project allows it, follows `write-spec`, and stops at `Draft`. `spec_lint.py` checks what the lines of a spec say: its size, its one capability, its open questions and its fix lines.

What a status switches on: `plan.md` and `tasks.md` are required from `Built` (S06), the ticket pattern applies from `Approved` (S08), and open tasks are forbidden from `Released` (S09). A feature that is `Superseded` or `Dropped`, or whose status is not valid yet, is exempt from those three checks; S07 is what catches the invalid status. The living spec is read one level deep: `specs/_living/<capability>/spec.md`.

The doctor checks the rules in the table. The numbering of requirement ids, the use of `history.md` and the shape of `specs/_living/` are conventions for people and reviewers; no script checks them yet.

## Three lanes, by the size of the work

Not every change needs a spec, and one spec is not allowed to carry everything. The test is whether the behaviour of the system changes.

| Lane | When | What it needs |
|---|---|---|
| **Fix** | Behaviour does not change: a bug fixed back to what the spec already says, a typo, formatting, a comment, a non-breaking dependency update, configuration, a test for behaviour that already exists | No spec. One task under `## Fixes` in the `tasks.md` of the feature that owns the behaviour, and the ticket id when the project has a tracker |
| **Spec** | Behaviour changes: something the system does is added, modified or removed | One feature: one `spec.md`, about 3 to 12 requirements, one capability named on a `**Capability**:` line |
| **Split** | More than 12 requirements, or two capabilities, or more than one pull request a person can review | One page of intent (the problem, what is in, what is out), then at most five features, each one deliverable on its own |

### A fix belongs to a feature

A fix is attached to the feature whose requirement the code was breaking. Find it from the origin the living spec gives the requirement (`specs/NNN-slug`), or from the feature that declares it. The pull request adds one line to that feature's `tasks.md`, under a heading `## Fixes`, already ticked:

```
## Fixes

- [x] SCRUM-412 Late fee was charged twice when a payment was split (005/FR-003)
```

- The line names the ticket, says what was wrong in the user's terms, and cites the requirement as `NNN/FR-001`. The test that would have caught it carries the same citation.
- The pull request quotes, word for word, the newest text of each requirement the fix restores: the entry under `## Modified` of a feature that is `Approved`, `Built` or `Released` and changes it, the one approved last where two such features change the same id; otherwise the text the living spec holds; otherwise the text of the spec that declares it. Beside the quote stands one sentence that says what the code does after the fix.
- The task is ticked in the same pull request that fixes it, so a `Released` or `Closed` feature never holds an open task (S09). `spec.md` of a closed feature still does not change.
- A fix moves no Status. The feature stays `Released` or `Closed`; only the line under `## Fixes` is new.
- Work that restores no requirement because it is not about the product's behaviour (a typo, formatting, CI, tooling, a dependency update) has no feature to attach to and needs no task line: the pull request and its ticket are the record.
- If no requirement says what the right behaviour is, this is not a fix: the behaviour is new, and it goes through the Spec lane.
- If the fix shows the spec itself was wrong, correct the living spec in the same pull request, only after the owner answers yes to one question that quotes the old and the new text, before the pull request is merged. Record the yes, with its date written `YYYY-MM-DD`, in the pull request's text and in the task line under `## Fixes`, which says the living spec was corrected, since a `Closed` spec takes no line under Decisions. No new feature is needed for that.
- A change in the Fix lane that adds a route, a screen, a column, a permission or an option has left the lane. The reviewer sends it back.
- A change that does something other than what the quote says has left the lane too, and the reviewer, the review of stage 5, sends it back; the one exception is the correction of the living spec above.

The number of lines under `## Fixes` is how many times a feature had to be repaired after release: read it before trusting a feature, and before planning the next one in the same area.

## What is owed

Work that is put off on purpose, after a hotfix or at any other time, stands in `docs/OWED.md` under the project's root: one file for each project, made when its first line is needed. The other places of a cause stay where `find-cause` rule 10 records them.

```
# Owed

- proof: the test that shows the fee charged twice
  - why: the payment service has no test account yet
  - who: Ann
  - written: 2026-12-23
  - closes: the test is in the suite and passes

- work: one place that charges a fee, where the hotfix patched the second
  - why: the hotfix was the smallest change
  - who: Ben
  - written: 2026-12-23
  - due: 2026-12-30
  - closes: the change is on `main`

## Closed

- proof: the test that shows the refund rounded down
  - why: the harm went on
  - who: Ann
  - written: 2026-12-20
  - closes: the test is in the suite and passes
  - closed: 2026-12-22, tests/test_refund.py
```

- The list is read by one form, that of the sample. A line starts at the left edge as `- run: text`, `- proof: text` or `- work: text`. A part of it stands below it as `- name: text`, indented by two or three blanks. A text that goes on over the next lines is indented by two blanks or more, and by four or more where it is itself a list. A heading starts with `#` at the left edge and holds no comment. Any other text is not in the form, and is read as a line whose kind cannot be read, under `## Closed` too: a sentence at the left edge, a heading indented by one to three blanks, an underlined one that is indented by less than four, a comment, a code block, an indented text that opens with `proof:`, and a part whose name opens with `proof`.
- A line holds its kind, `project` (the project, where the repository holds several), what is owed, `why` it was left, `who` does it, `written` (the day it was written, as `YYYY-MM-DD`) and `closes` (what closes it). A line under `## Closed` also holds `closed`, what closed it: `closes` was written when the line was opened and does not show that it happened.
- Its kind is one of three. `run` is the full run of a hotfix that went out before it. `proof` is what the next ordinary release must not go out without: a test or a check that should show released behaviour is right and does not exist yet, or the removal or repair of a faulty change that is still on `release.pr_target` after a rollback or a switch turned off. `work` is anything else put off.
- A line of `work` also holds `due`, a date to be done by, set by the owner, and 7 days after the day the line was written where the owner said none.
- A line is open until it stands under `## Closed`. It is never deleted, and moves there with what closed it: a line of `proof` or `work` in the change that closes it, a line of `run` in the next change after the run that passed.
- A line of `run` is closed by a full run that passed on the released code or on later code that holds the fix; the full run of the next ordinary release is one.
- In a project with `full_run: true` the release check exits 0 only when no line of `proof` is open, none under `## Closed` lacks its `closed`, and none whose kind cannot be read stands in the list, open or closed.
- A change that only adds lines to the list waits for no release check, since a new line of `proof` would hold the change that brings it. While a full run and its release go on it waits like any other change, unless it belongs to a hotfix (`flow`, stage 6).

## Rules

| Id | Rule |
|---|---|
| S01 | `.claude/kit.yml` exists, is version 2, has no unknown keys, and each project has `name`, `interface` (true or false), a `root` inside the repo, a `test` that runs something and whose entries join commands with `&&` only (the exit status of `a \|\| b`, `a; b`, `a \| b` or `a &` is not the tests'), `release.pr_target`, `release.deploy_branches`, `tracker.type` and, unless that is `none`, `tracker.id_pattern`; `full_run`, where there is one, is `true` or `false`, and a project without it is off (`true`: full runs of its tests are recorded and asked for before a release, `references/full-run.md`); `reads`, where there is one, is a list whose items each hold a `test` entry of the project, word for word and once, under `test`, and what it reads under `paths`, and `read_by_none` a list of what no entry reads: files and directories git tracks, from the top of the repository and not the top itself, none in both keys (`references/full-run.md`, "The report on a change"); `scan`, where there is one, holds no other list than `code_also` and `tests_also`, each of patterns that are not empty, do not start with `/` and hold no `..` ("A finding that looks wrong"); `hotfix_deputy`, where there is one, is the name of one person, who may say yes to a hotfix beside the owner (`references/hotfix.md`); a `schema`, where there is one, has `engine` (`postgresql`, `mysql`, `mariadb` or `sqlite`), `image` (with a digest or a tag other than `latest`; none on `sqlite`), `runner`, `migrate`, `migrations` and no key but these and, on `postgresql`, `schemas`; a `rating`, where there is one, stands beside a `schema` and has no key but `framework` (`laravel`), `leave_out`, `money`, `accepted`, each item of which has `rule`, `why`, `by` and `date`, and `tenant`, which has `column`, `table` and, where some tables are apart on purpose, `without`, each item of which has `on` and `why` (`tenant: {column: shop_id, table: shops, without: [{on: currencies, why: one list for every shop}]}`); an item of `accepted` names T1, T2 or T3 only beside a `tenant`, and never T4; every deviation has `rule`, `reason`, `fix`, is listed once on a rule that names nothing, and names what it covers where the rule names things. A rule that names things (S04 to S09, S11, S18, S19) may have several entries, each with its own reason, fix and names; a name held by two entries is a gap of S01. A deviation on S01 or S20 is a gap of S01. |
| S02 | `CLAUDE.md` exists, is 150 lines at most, and has no blank of the kit template left unfilled |
| S03 | `.specify/memory/constitution.md` exists and has no blank of the kit template left unfilled |
| S04 | `specs/` holds only `NNN-slug/` directories, `_living/`, `README.md`, the generated `INDEX.md` and `.kit-refs-baseline.json`; no number is used twice |
| S05 | No feature lives under `.specify/specs/` |
| S06 | Every feature has `spec.md`; from `Built` on it also has `plan.md` and `tasks.md` |
| S07 | Every `spec.md` has exactly one valid Status line, outside comments and code blocks |
| S08 | In a project with a tracker, every `spec.md` has a Ticket line, and from `Approved` on it matches the tracker pattern. Not judged when `tracker.type` is `none` |
| S09 | `tasks.md` lists its tasks as checkboxes (`- [ ]` / `- [x]`), not counting `## Fixes`; `Released` and `Closed` features have no open checkbox anywhere in the file. A line with no checkbox is not a task. A task that will not be done leaves the list in one of two ways, with no checkbox: dropped, below a line that starts with `Not done` and says that it is no longer open, why, and what it does not prove; or moved, under a heading `## Moved out`, below a line that names the spec or feature that takes each, or says that each needs its own spec. A `tasks.md` still holds at least one checkbox, so a feature none of whose tasks was done is `Dropped` or keeps a checkbox for the work it did |
| S10 | Once a feature is `Closed`, `specs/_living/` has at least one `<capability>/spec.md` |
| S11 | Every `Closed` feature is cited in `specs/_living/` as `specs/NNN-slug` |
| S12 | `docs/ARCHITECTURE.md` exists, starts with the kit pin, and is 200 lines at most |
| S13 | `docs/diagrams/map.refs.json` exists and carries a commit as its pin |
| S14 | The project's gate is the gate of the kit version it pins: the kit's template, unchanged. Where the manifest has no `gate`, or `gate: workflow`, it is `.github/workflows/kit-gate.yml`, with `ref:` set to a commit and its tag in a comment (`ref: <commit>  # v1.2.3`). With `gate: hook` it is `.githooks/pre-push`, with `KIT_REF=` set to a tag and `KIT_COMMIT=` set to its commit, held by git's index with mode `100755`; it guards the author's clone, not the release: a merge in GitHub's web interface and a push from a clone that has not switched the hook on are not judged. A project holds one gate: the file of the other gate is a gap where it is there (under `workflow`, only a `pre-push` that holds a `KIT_REF=` line, the kit's hook) |
| S15 | `.claude/settings.json` registers the marketplace and enables the plugin |
| S16 | A project with `interface: true` has `docs/VOICE.md` and `docs/DESIGN.md`: no line of the template left unfilled, and at least three lines of text each |
| S17 | Each project names under `audit` at least one command that checks its dependencies for known vulnerabilities; that command runs something, and each entry joins commands with `&&` only, so its exit status is the audit's. Skipped where no audit is named and git tracks no dependency manifest for the project (`requirements*.txt`, a `requirements/` directory of `.txt` files, `pyproject.toml`, `setup.py`, `setup.cfg`, `Pipfile`, `Pipfile.lock`, `poetry.lock`, `uv.lock`, `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `composer.json`, `composer.lock`, `go.mod`, `go.sum`, `Cargo.toml`, `Cargo.lock`, `Gemfile`, `Gemfile.lock`, `pubspec.yaml`, `pom.xml`, `build.gradle`, `build.gradle.kts`, `*.csproj`). A manifest in the project's root or above it, up to the git root, is the project's; one below the root of another listed project is that project's |
| S18 | `CLAUDE.md` names nothing that is gone: no path git once held and that was deleted or moved, no skill or agent of the project that does not exist, and each `test` command of the manifest is in the file or the file names `.claude/kit.yml`. The words around a path are not read: to write of a thing that is gone, write its name without backticks, or list it under `names:` of a deviation on this rule. In a repository of several projects the file at the git root is judged too, with the 150 lines of S02; a deviation for that file goes in the top-level `deviations` list. Without the whole history (a shallow clone) the rule is skipped, not passed |
| S19 | Each `test` entry of a project is run on pull requests by the project's own CI: a `run:` step of a workflow file under `.github/workflows` holds the words of the entry, in order and with its own `&&` (assignments such as `CI=1` in front of a command are left out), as the last command of its line, and the workflow's `on` names `pull_request` with no `branches` filter or with one that lists `release.pr_target` by name, and with no `types` list that leaves out `synchronize`. A step is read line by line, in `bash` or `sh`, and only while its lines are plain: empty, a comment, or one simple command; the last line of the step may join several with `&&`. A step that holds anything else before the entry or with it (a pipe, `;`, a group, an `if`, a function, a substitution, a heredoc, `set +e`, a `cd` that is not one path written out) is named as not judged, with the line. A step does not count under `continue-on-error` (unless `false`) or `if: false`, on itself or on its job, nor when the directory its command names is not the directory the entry names, the project root for an entry with no directory option (where a command runs is read from `working-directory` on the step, `defaults.run.working-directory` or a plain `cd <path>` before it, and joined with the path of its directory option). A directory option is `uv --directory <path>`, `go -C <path>` or `make -C <path>` written directly after the program, the path a word of its own, written out, inside the repository and followed by another word; it is read only in an entry of one command and in the command of a step that is matched against one: the entry `uv --directory api run pytest -q` is run by the step `uv run pytest -q` under `working-directory: api`, and the entry `go test ./...` of a project at `api` by the step `go -C api test ./...` at the git root. Every other way to name a directory is matched word for word: `uv --project X`, `uv --directory=X`, `uv run --directory X`, `go -CX`, `make --directory X`, `npm --prefix X`, `pnpm -C X`, and an entry `cd X && ...`, which no step under `working-directory: X` runs. A job of a workflow that counts which calls a workflow file of the same repository (`uses: ./.github/workflows/<file>`) is followed, one level deep: the `run:` steps of that file are read the same way, and where they run is read from that file alone. It is followed only when the file is there, can be read as a workflow and holds `workflow_call` under `on`, and the calling job is not under `if: false` or `continue-on-error`. Every other `uses:` on a job (a workflow of another repository, a path below `.github/workflows`, a call made by a called file or by a workflow that does not count), a job that holds a step using a local action (`uses: ./...`), and a workflow file that cannot be read as one, are named as not judged. In a project with `full_run: true` a step that runs the run command, `python3 <path>/kit-init/scripts/full_run.py --project <name> --again`, counts for every entry of that project under the same conditions, but for the directory it runs in, since the run command runs each entry from the project's root. Without `--again` it does not count: it starts no test where a record passed. The gate runs no test of a project. Skipped where the project has no `test` entry or no `release.pr_target`, which S01 reports |
| S20 | The commits not yet on `release.pr_target` (reachable from `HEAD` and from no `<remote>/<pr_target>` remote-tracking branch) are judged against the history of each spec file, read whole and through every parent of a merge; a feature is its number, so a renamed directory or a move out of `.specify/specs/` stays one feature. A gap names a spec first committed past `Draft` (`Approved`, `Built` or `Released`); each requirement or success criterion whose text a commit changes while its spec is past `Draft`, unless a line added under that spec's own `## Decisions`, in that commit or a later one not yet merged, holds a date written `YYYY-MM-DD` and names the id (`013/FR-001` or `FR-001`); and each move from `Draft` past it to which no such commit adds a dated line. A merge commit, a deleted spec and a version that is `Closed`, `Superseded` or `Dropped` are not judged. No deviation covers it: a finding is cleared before the merge, by a later commit that adds the dated line, or, for a spec first committed past `Draft`, on a new branch whose Draft is committed first. A shallow clone, a project with no `release.pr_target` and a missing remote-tracking branch of it skip the rule, each with the command that removes the skip |
| S21 | The check of the business document (`business-doc/scripts/business_check.py`) is run on a project that has `docs/business/`: with no finding the rule passes; with findings it prints `STALE`, each finding and the command of the check, and counts as a note, so it never counts as a gap and leaves the exit status and the gate's verdict as they are; it needs no deviation, since nothing is to cover. Skipped where the project has no `docs/business/`, a page cannot be read (its source does not parse, its `@meta` holds no `repo_revision`, or a commit it is pinned at is missing from the clone) or the check crashes, each with its reason |
| S22 | The schema file, `docs/diagrams/schema.json`, is compared with `HEAD` in a project whose entry has a `schema`: where the entry and the migration files are those it was built from the rule passes; where one has changed, or the file is missing or cannot be read, it prints `STALE`, what changed and the command that builds the file (`map-project/scripts/schema_file.py`), and counts as a note, so it never counts as a gap and leaves the exit status and the gate's verdict as they are; it needs no deviation. Skipped, with the reason, where the project has no `schema`, or one that is not committed or that S01 reports, and where git cannot read `HEAD` or its manifest |
| S23 | The list of what is owed, `docs/OWED.md`, is printed in a project that has one: each open line, those whose `due` has passed first and marked `LAPSED`, and each line that lacks a part "What is owed" asks for, with what it lacks. It stands under `OWED` and counts as a note, so it never counts as a gap and leaves the exit status and the gate's verdict as they are; it needs no deviation. With no open line and none that lacks a part the rule passes. In a project without the list nothing is printed |

## A finding that looks wrong

A script of the kit reads a project by rules, and a rule can meet a project it does not know. Before anything is changed, find out which of these it is:

- The project is wrong: correct the project.
- The script does not know how the project is built, for example it calls a requirement untested that a test cites, or says that it did not read a file: correct the key `scan` of the project in `.claude/kit.yml`. An agent may do this by itself. `code_also` adds files `spec_refs.py` reads, `tests_also` adds files it takes for tests; each is a list of patterns from the root of the project, matched by git (`e2e/**`, `**/*.conf`; `*.conf` alone matches only beside the root, and a folder named `[id]` is written `[[]id]`; write `/` and never `\`, which git reads in another way on Windows).
- A file is meant to be left out: only by the line `spec-refs: ignore` in its first 40 lines, and only after the owner said yes. The baseline shows the rise.
- The script itself is wrong: do not edit its copy, neither in the plugin nor in the cache of the gate, and do not bend code of the project to please it. The next version overwrites the copy, and a check that the checked can change checks nothing. Write a line of `work` whose text starts with `kit:` into `docs/OWED.md`, for example `- work: kit: spec_refs.py takes a command for a test`; its `why` says how to show the defect, and it closes when the project has moved to a version of the kit that repairs it.

## Two layers

**The frame** is this repository: the layout, the conventions, the rules, the loop, the skills and the scripts. It is the same in every project and is never edited inside one.

**The project's own files** are what running the frame leaves behind in a repository. They are how the same frame fits different projects:

| File | Holds | Written by |
|---|---|---|
| `.claude/kit.yml` | Facts: commands, branches that deploy, tracker, `interface`, recorded debt | `kit-init` or `kit-adopt`, from the user's answers; an agent may add to `scan` by itself |
| `CLAUDE.md` | What must never break, and where to read next | the same, with the user |
| `.specify/memory/constitution.md` | The project's own principles | `kit-init` from the user's answers; changed afterwards only by a person, through a pull request |
| `.claude/skills/<domain>/` | The rules of one domain of this project; each correction from the user adds a line | whoever works in that domain |
| `docs/ARCHITECTURE.md`, `docs/diagrams/` | The map, traced from the code | `project-mapper`, in a clean context; a session that did not write the code may run `map-project` itself |
| `docs/VOICE.md`, `docs/DESIGN.md` | How the product talks and looks | with the user |
| `specs/_living/` | What the system does today | `feature-closer`, one closed feature at a time |
| `specs/INDEX.md`, `specs/.kit-refs-baseline.json` | Generated | the scripts |

A project file holds facts and knowledge about that project. It never holds an alternative to the frame: a different layout, another status vocabulary, a rule switched off. Where a project cannot follow the frame yet, that is a deviation with a fix, not a setting.

The constitution and the domain skills add to the standard; they do not replace its layout or conventions.
