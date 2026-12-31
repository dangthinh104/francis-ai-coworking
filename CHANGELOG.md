# Changelog

What changes for a project that uses the kit, newest first. Each version says what can turn a green gate red after moving to it, and how to clear it.

A project moves to a version by writing its gate again with that version's scaffold: `kit_scaffold.py --repo . --gate`. Until it does, the doctor reports S14 as a gap. Tags in this repository never move: a fix is a new version.

## 0.32.0

New:
- **`spec_refs.py` says what it did not read.** `--report` and `--check` name the first five tracked files, other than Markdown and the specs, that cite a requirement and were not read, and give their number. This stops nothing. The script also reads 18 endings more: `.mjs`, `.cjs`, `.mts`, `.cts`, `.kts`, `.xml`, `.svelte`, `.swift`, `.dart`, `.scala`, `.ps1`, `.gradle`, `.tf`, `.c`, `.h`, `.cpp`, `.css` and `.scss`. `--fix` rewrites nothing in them.
- **A project adds its own files** by a new key of its entry in `.claude/kit.yml`, `scan`. `code_also` lists patterns of files the script is to read, `tests_also` patterns of files it is to take for tests, for example `app/src/androidTest/**`.
- **"A finding that looks wrong"**, a section of `STANDARD.md`: when to correct the project, when the key, and what to do where the script itself is wrong. Its copy is not edited.
- `copy_audit.py` says how many files it did not read, by ending, and `kit_detect.py` warns where it finds no command of tests.

Changed:
- In a project with `full_run: true`, S19 counts a CI step that runs `full_run.py` only with `--again`. Without it the step starts no test where a record passed, and such a record can be written by hand.
- `full_run.py` starts nothing where S01 reports a gap in the manifest, and exits 2. Without `--again` a content that already has a record that passed is still answered from that record first.
- `spec_refs.py` reads `.claude/kit.yml` where there is one, so it needs PyYAML there, and exits 2 where the file cannot be read.
- A closed line of `proof` in `docs/OWED.md` holds the release until its new part `closed` says what closed it. The doctor names every closed line without that part, as a note.
- The report at a push ends by saying that it is no reason to leave a test out.

Fixed:
- A record without the address of a CI run no longer stops the release check with an error nobody can read.
- With `FRANCIS_KIT_SHARING` set by hand `full_run.py` exits with an error and no longer with 0.
- The report on a change reads the records a partial clone holds with git 2.39 too.

What can turn a gate red when you move:
- **Files read for the first time.** They can raise `contested`, `undefined` or `ignored_files` above your baseline, or show a `dead` citation. Correct the citations, or record the rise with `spec_refs.py --write-baseline --allow-rise` and say why in the pull request. A `dead` citation is always corrected.
- **S19, with `full_run: true` only.** Add `--again` to the CI step.
- **The release check, with `full_run: true` only.** Add the part `closed` to each line of `proof` that already stands under `## Closed` in `docs/OWED.md`.
- **A CI step that runs `full_run.py`.** It fails where S01 reports a gap in any project of the manifest. A sparse checkout that leaves out the folder of a project is such a gap: check out all of them.

The gate templates are those of 0.31.0 except their pin lines.

An older kit reports `scan` as an unknown key (S01). Write your gate again from this version first, then add the key.

## 0.31.0

New:
- **A report on a change.** `change_report.py` says for each `test` entry of a project whether it already passed on this content (`passed`), whether the change reaches it (`not reached` where it does not), or whether it is to run (`to run`), and which features the change reaches. It works in any language: it reads git, the manifest and the records of `full_run.py`, and starts no test. `passed` comes only from such a record, never from an ordinary test run. Run by hand it first fetches the records from `origin`; `--offline` leaves that out. It is a report and no reason to leave a test out: every entry still runs where it ran before. The page is `references/full-run.md`, "The report on a change".
  - What an entry reads stands in a new key of the project, `reads`, which lists paths for each `test` entry. Start with this key alone. A file that no item names counts for every entry, which costs a run and makes no answer wrong. An item has to list every path its entry reads: one that is missing there and stands in another item makes the answer wrong.
  - A second key, `read_by_none`, holds the paths no entry reads. Once a test begins to read one of them, the answer for its entry can be wrong, so put a path there only after a search of the tests. Beside `passed` and `not reached` the report names the first five files it left out because of each key, and gives the number of the others; its short form gives the numbers only.
- **The `pre-push` hook prints the short form of that report** on a push of a branch that the gate lets through, in a repository where a project has one of the two keys. It speaks of the files checked out, not of the commits pushed: on a push of another branch than the one checked out, it does not describe that push. The hook refuses nothing because of it. This report asks no remote, and is stopped after 10 seconds. A pass stands there with its time and its system.

Changed:
- **`full_run.py` runs for every project**, also one without `full_run: true`, which it refused before. It records the run and shares the record through `origin` in the same way. `release_check.py` still asks only about a project with `full_run: true`, and S19 counts a CI step that runs `full_run.py` only there: in any other project keep the plain test step.

No gate turns red when you move. The keys `reads` and `read_by_none` are unknown to an older kit, whose gate fails on them (S01). Write your gate again from this version first, then add them to the project's entry.

Once a project has the keys, S01 also fails when git no longer tracks a path in them, or when a `test` entry is reworded and its item is not. Change the key in the same commit.

The workflow template is the one of 0.18.0 except its pin lines. The `pre-push` template has changed: a project whose gate is the hook gets the report only after it writes its gate again.

## 0.30.1

There is no 0.30.0 here: a review of it found faults in the new scripts, which this version does not have.

New:
- **A record of the full run.** A project that sets `full_run: true` in its own entry under `projects:` in `.claude/kit.yml` runs its whole suite with `full_run.py`, which records the result as a git note on the content it ran on. `release_check.py` then says whether the content of a commit passed. Content that passed is not run a second time. A record is evidence, not a signature: whoever can push can write one. The page is `references/full-run.md`.
  - The command pushes the record to `origin`, and that push runs the project's `pre-push` hook. Where `origin` refuses it or does not answer, the command shows what git and the hook said and exits 1, even when every test passed. A push `origin` refuses without naming a hook or a rule is made up to eight times, and the hook runs each time. A CI job needs `contents: write` for it, which a pull request from a fork never has: keep a plain test step for those.
- **Worked examples for risky rules.** A rule about money, permission, a state that cannot be undone, or a limit that refuses or costs carries examples with concrete values, which the owner approves with the spec. While building, a break check in a scratch copy shows that the test of each example fails when the rule is broken.
- **A hotfix has a page**, `references/hotfix.md`, from stopping the harm to the full run made afterwards. New code goes out on the yes of the owner, or of the one person a project names under `hotfix_deputy` in its entry. It does not wait for the release check, and it leaves a line in the list below. With neither of them within reach, only a rollback is made or a switch turned off.
  - The branch rule has an exception for it. Where merging into the pull request target deploys, that yes covers the merge too, so a deputy may merge a hotfix. With neither within reach, the merge of a rollback is made without a yes. Where the target holds unreleased work, a hotfix may reach a deploy branch by a pull request of its own, cut from the released code, and never by a direct push.
- **A list of what is owed.** Work put off on purpose stands in `docs/OWED.md`. The doctor shows its open lines under the new rule S23, the lapsed ones first. In a project with `full_run: true`, an open line of kind `proof`, or any text there that is not in the form `STANDARD.md` ("What is owed") gives, makes the release check exit 1. A stray sentence, a comment and a code block are such text. The check answers for the whole commit, so in a repository of several projects one such line holds them all.
- **A changed requirement has a test that shows the change**: it fails on the old code and passes on the new, and both runs are in the pull request. A test that still passes needs no edit.

No gate turns red when you move. The keys `full_run` and `hotfix_deputy` are unknown to an older kit, whose gate fails on them (S01). Write your gate again from this version first, then add them to the project's entry: at the top level of the file they fail S01 in this version too.

The release check stops nothing by itself. For a project with `full_run: true` the `flow` skill tells a session to release only when it exits 0; for your own release step, make it wait for that exit status.

The gate template is the one of 0.18.0 except its pin lines.

## 0.29.0

New:
- **A survey before the closes.** Ask `close-feature`, or the `feature-closer` agent, to survey several features: it reads each against the code, changes nothing, and gives one numbered list of everything in the way of their closes. Each difference comes with the text the requirement would have if the code is right, so that one answer settles it.
- **A close stops on an unfinished Status note.** Where the `**Status note**:` says that something a requirement asks for was not built, run or checked, the close quotes it and asks.
- **What a person sees is a requirement.** The order of a list, what decides a tie, what is left out, a default, a limit and a rounding go into `spec.md` and not into the plan alone. `write-spec` asks about them, stage 3 of `flow` does not end without them, and a close lists those with no requirement. The owner can decline one with a line under Decisions.

No gate turns red when you move. A close of a feature written before this version may stop where it did not before, on a Status note or on a rule that only the plan holds.

The gate template is the one of 0.18.0 except its pin lines.

## 0.28.1

Fixed, in the pictures of the schema and the schema file:
- **SQLite keys that may be NULL.** A foreign key through a primary key that may hold NULL (a `text primary key`, not an `INTEGER PRIMARY KEY`) shows its parent as one that may be missing.
- **A column with two foreign keys.** One into a schema that is read and one into a schema that is not: both tables are named beside its type, and the rating counts Q1 once for each key no index covers.
- **PostgreSQL schemas with a dot.** The schema file keeps the tables of the schemas `schemas` names and no others, also beside a schema whose name holds a dot (`App` and `App.x`). Where a table of a named schema and one of another get the same name from the reader, the run exits 1 and names both.
- **The card's words.** It no longer says `FK →` marks a foreign key to the table itself; such a key has the FK badge and `→` with the table's own name, and no line.

Nothing turns red when you move, except the schema file of a PostgreSQL project where two tables get the same name as above: it now stops with exit 1 instead of keeping the wrong one. The gate template is the one of 0.18.0 except its pin lines.

## 0.28.0

New:
- **Line ends are not an edit.** A tracked file whose working copy differs from the index only by a carriage return before each line feed (a checkout with `core.autocrlf` on Windows, for example) no longer adds `, with uncommitted changes` to the gate's verdict line. A staged change, a change of mode, an added or removed last line feed and any other edit still count, and so does every file git cannot judge.
- **A cited line that grew.** Where text was put into a cited line at one place and the line still stands beside a line that stood beside it, `cite_refs.py` reports `changed` instead of `lost`, with the old and the new text. `--check` still fails on it; `--fix` re-points it and prints each line it moved. Read the new text before you run `--fix`: a deleted line followed by one that begins with the same text is reported the same way. A line that grew in more than one place is `ambiguous`.

Nothing turns red when you move: a citation reported `changed` failed `--check` before as `lost`, and the verdict line only loses a suffix.

The gate template is the one of 0.18.0 except its pin lines.

## 0.27.0

New:
- **A hooks path that runs another checkout's hook.** Linked worktrees of a repository share `core.hooksPath`. Where it holds an absolute path to the `.githooks` of another checkout, a push from here runs that checkout's hook and the kit it pins. The doctor now says so in its note on the hook, with the command that clears it: `git config core.hooksPath .githooks`. Write the setting as `.githooks`, never as an absolute path.
- **The `spec-writer` agent says what it never does** in its description: it does not commit or push, keeps its guesses out of the spec, and drafts nothing for a fix or for a request of more than one capability. It reads a brief against these limits before any work.

Nothing turns red when you move: the new note is a note, and the doctor's `summary:` line counts the same.

The gate template is the one of 0.18.0 except its pin lines.

## 0.26.0

New:
- **The tenant of a shared database.** Where several customers share one database, the part `tenant` of the entry `rating` names the column that marks a customer, the table of the customers, and the tables apart on purpose with the reason. The rating's report then holds a section with four rules: shared tables and tenant columns that may be null (T1), foreign keys between two tenant tables that do not hold the column in the same place (T2), tenant tables with no index that begins with it (T3), and unique keys without it (T4), listed for a person to decide and counted nowhere. It says that triggers, row-level security and the code are not read. `references/schema-rating.md`, section "The tenant".

Nothing turns red when you move:
- **Without `tenant`** the report is the same as before, and the pictures do not change.
- **Add `tenant` only after your gate pins this version**: S01 of an older one reports an unknown key. S01 of this one reports an item of `accepted` that names T4, or T1 to T3 in an entry without `tenant`.

The gate template is the one of 0.18.0 except its pin lines.

## 0.25.0

New:
- **The schema file.** A project that names its database engine and its migration command under `schema` in `.claude/kit.yml` gets `docs/diagrams/schema.json` from one command, `map-project/scripts/schema_file.py`: its tables, views, keys and indexes as the migrations build them. The migrations run in a container that reaches an empty temporary database and nothing else; the schema is read with tbls; everything created is removed. PostgreSQL, MySQL, MariaDB and SQLite. It needs Docker. `references/schema-file.md` tells how to write the entry.
- **Rule S22** says `STALE` when a migration, an image or the command changed since the file was built: a note, never a gap.
- **The rating of a schema.** `map-project/scripts/schema_rating.py` counts fourteen named rules on query speed, consistency and good practice, each with its source and the engines it holds on, per rule and with no total. An optional entry `rating` names the framework, tables to leave out, columns of money, and findings a person accepted with the reason. It is a report: no finding blocks a pull request. `references/schema-rating.md`.
- **The schema drawn with its rating.** `map-project/scripts/schema_draw.py` writes one archify candidate for each picture of the plan `docs/diagrams/erd/pictures.yml`, with the findings beside each table and column. `--check` says which are behind. `references/schema-pictures.md`.
- **`find-cause` looks for the same cause everywhere** it holds, by a pattern drawn from the cause and not from the name in the report, and the pull request says what was searched and found.

Nothing turns red when you move:
- **A project with no `schema` entry** sees `SKIP S22`, so the doctor's `summary:` line counts one skip more.
- **Add `schema` or `rating` only after your gate pins this version**: S01 of an older one reports an unknown key.

The gate template is the one of 0.18.0 except its pin lines.

## 0.24.1

Fixed:
- **Git is started by its full path.** Every script and hook of the kit finds `git` on the `PATH` and never in the current directory. On Windows, where a terminal or CI does not set `NoDefaultCurrentDirectoryInExePath`, a `git.exe` committed at a project's root ran instead of git when a kit script ran there. Only `git.exe` is taken on Windows, never a `git.cmd`, which would run through cmd.exe. `taskkill`, which stops a git that timed out, is started from System32 for the same reason.

Nothing turns red when you move: where git is on the `PATH`, every script behaves as before.

The gate template is the one of 0.18.0 except its pin lines.

## 0.24.0

New:
- **The kit helps you install archify.** The business document's preflight checks that node is 18 or above and reads archify's version. It warns below 3.3.4, the lowest version the kit was tested with, or where the version cannot be read, and gives the install command.
- **Install on your yes, never otherwise.** Where archify is missing or old, the `business-doc` skill offers archify's published install steps (`npx -y skills@latest add https://archify.si ...`), which run third-party code from npm, and runs them (`install_archify.py`) only after your own yes in the main session: never during a close, never in a subagent. It stops before installing when the package lists anything but `archify` and `archify-pr`, or when an `archify` directory the installer does not manage is in the way, and it never moves or deletes anything itself.
- **What was learned about archify** is kept in `plugins/francis-kit/references/archify.md`: fourteen lessons, each with what to do and how to tell.

Nothing turns red when you move: the preflight's warning is a line of output, and the close only reports that the document was not refreshed when archify is not installed.

The gate template is the one of 0.18.0 except its pin lines.

## 0.23.0

New:
- **A business document for readers who do not code.** The `business-doc` skill writes pages under `docs/business/`, an index page and one page per capability, from the requirements in force traced into the code. Each flow step and business rule cites its requirement and its code at one commit; the pages are drawn with archify (a skill of your own, not bundled) and committed with their HTML.
- **Its check, `business_check.py`,** says what has moved, gone or fallen out of force, a step or rule with no requirement or no code, a page whose HTML no longer matches its source, and a requirement added since the index page was written. It needs neither archify nor node.
- **Rule S21** prints the check: `PASS`, `STALE` (a note, never a gap) or `SKIP` with its reason.
- **Kept current.** `close-feature` runs the skill again after a close and commits only its files, in one more commit, and says in its report whether the document was refreshed and why not. Between closes, `refresh.py` re-points moved citations, pins and renders the pages again, and changes nothing on a page with a broken citation.

Nothing turns red when you move:
- **A project with no `docs/business/`** sees `SKIP S21` with `no docs/business/: nothing to check`, so the doctor's `summary:` line counts one skip more.
- **A document that fell behind** shows `STALE` under S21, a note: run `refresh.py`, or the skill again.

The gate template is the one of 0.18.0 except its pin lines.

## 0.22.0

New:
- **A report after the commit.** A third hook runs after each Bash call. When the call committed a spec that becomes, or is first committed as, Approved, Built or Released, or a changed requirement or success criterion of a spec that already is, and no prompt before the call asked about it, the session and the person are told at once, with what clears each item at the gate. It cannot stop or undo the commit, and it never blocks. The hook before the commit keeps a small record per call in the system's temporary directory (`francis-kit-records`), deleted after the call or after 24 hours; `SECURITY.md` says how that directory is guarded. What the report does not see is under "Known limits" in the README.
- **An id may carry a one-letter suffix.** `FR-152b` is a requirement of its own, ordered after `FR-152`, and is counted, cited (`008/FR-152b`), linted and read by S20 on its own. A token such as `FR-152B`, `FR-152bb` or `FR-3xx` is no id at all, where it used to read as `FR-152` or `FR-3`.
- **The commit hook asks `could not check`** where it was silent: a spec version a partial clone lacks, and a spec file that cannot be read.
- **`SECURITY.md` and `CONTRIBUTING.md`** in this repository, and the README's known limits of the hooks as lists.

Can turn red when you move, only where a project writes such ids:
- **`specs/INDEX.md` is stale** where a feature declares a suffixed id or a token that is no longer an id. Run `spec_index.py --root .` and commit the index.
- **The lint:** `declared twice` for a suffixed id declared twice in a Draft or Approved spec (remove one); `fix cites NNN/FR-175, which no feature declares` for a `## Fixes` line that cites a parent only suffixed lines declare (cite the suffixed id).
- **`spec_refs.py --check`:** a citation `NNN/FR-152b` that feature NNN does not declare is now `dead`, and a bare suffixed citation `contested` or `undefined`. Cite the id the feature declares.
- **S20,** on a branch not yet on `release.pr_target`: a suffixed id changed in an approved spec needs a dated line under Decisions naming it with its suffix.

The gate template is the one of 0.18.0 except its pin lines.

## 0.21.0

New:
- **The plugin asks before a commit records an approval.** Before a Bash call that holds the words `git` and `commit`, a second hook raises a permission prompt when the commit could record a spec that becomes Approved, Built or Released, or a changed requirement or success criterion of a spec that already is. It reads what the commit would record, from the index and the working tree, not how the file was written. The prompt is a confirmation, not the approval, and the hook never blocks a commit. What it does not see is under "Known limits" in the README.

Nothing turns red: the hook is not part of the gate. The gate template is the one of 0.18.0 except its pin lines.

## 0.20.1

- **S20 skips when git cannot read the spec history.** A failing `git log` or `git cat-file` prints `SKIP S20 (the spec history): <git's error>: run git fsck` instead of stopping the doctor. The skip of a partial clone that lacks versions of the spec files is now stated with the others.
- **`cite_refs.py`'s docstring** says what it exits when it finds no citation file: 1 under `--check`, 0 in the other modes.

Nothing turns red; the gate template is the one of 0.18.0 except its pin lines.

## 0.20.0

New:
- **The doctor reads the spec history (S20).** On the commits of a branch that are not yet on `release.pr_target`, it names a spec first committed past `Draft`, a requirement or success criterion changed while its spec was `Approved`, `Built` or `Released` with no dated line under that spec's Decisions naming the id, and an approval with no dated line. History already merged is never judged, and S20 cannot be recorded as a deviation. A shallow clone, a project with no `release.pr_target`, or a clone with no remote-tracking branch of it skips the rule.
- **A fix quotes what it restores.** The pull request of a fix quotes, word for word, the newest text of the requirement it restores beside what the code does after the fix. Changing a requirement of an approved feature needs a yes to one question that quotes both texts, and a dated line under Decisions. The Draft is committed before the approval question, and the review of stage 5 is recorded in the pull request.

Can turn red when you move:
- **S20 reports a gap** on a branch that approves a spec, or changes an approved requirement, with no dated line under that spec's Decisions. Add the dated line in a later commit on the branch. A spec first committed past `Draft` is cleared on a new branch whose first commit holds the Draft.

The gate template is the one of 0.18.0 except its pin lines. The doctor's `summary:` line gains one count per project.

## 0.19.0

New:
- **The doctor says when git does not start the hook.** Under `gate: hook`, in a clone whose `core.hooksPath` is not `.githooks`, the doctor prints a note with the command that switches the hook on (`git config core.hooksPath .githooks`), or, where a hook manager runs the clone's hooks, says to have it start `.githooks/pre-push`. A CI run (`CI=true`) gets no such note.
- **The doctor's `summary:` line counts its notes**, ending in `, 1 note` or `, <n> notes` when there are any.
- **`map_check.py` counts fewer files as changed since the pin:** the map, its citation file, and a gate file changed only on its pin lines are left out.
- **`shrink-claude-md`** prints from the code each count that moves into a new file before it asks anything, and stops when one differs from `CLAUDE.md`.

Nothing turns red: no verdict changes, and the gate template is the one of 0.18.0 except its pin lines. A script that reads the `summary:` line whole may need to allow the count of notes at its end.

## 0.18.0

New:
- **The gate pins a commit.** Both gate templates name the commit of the kit's tag and keep the tag beside it: `ref: <commit>  # v<version>` in the workflow, `KIT_COMMIT=` beside `KIT_REF=` in the hook. A tag moved later no longer changes what a gate runs. Writing a gate now reads the kit's repository over the network (`git ls-remote`, 60 seconds at most), and writes nothing when it cannot.

Can turn red when you move:
- **S14 reports `does not pin the kit to a commit and its tag`** for a gate that pins a tag. Write the gate again with `kit_scaffold.py --repo . --gate`.

## 0.17.0

New:
- **The plugin's first hook.** It is active as soon as the plugin is enabled: before an Edit or Write adds an `Approved` Status line to a `specs/NNN-*/spec.md`, Claude Code shows a permission prompt. The prompt is a confirmation, not the approval, and the hook never blocks an edit. It is turned off only by disabling the plugin or by `disableAllHooks`. What it does not see is under "Known limits" in the README.

Nothing turns red: the hook is not part of the gate.

## 0.16.2

New:
- **`claude_md_shrink.py merged`.** After a merge or a finished rebase of a branch that applied a shrink, it names each line that one side added to `CLAUDE.md` and that the merged result lost. Run it before you push, and paste its output. It exits 1 when a line is lost and 2 when nothing could be checked.
- **Map pins.** `cite_refs.py --fix` prints a `map pin:` line, and the doctor a `note: S13`, when the pin on line 1 of `docs/ARCHITECTURE.md` is behind the pin of `docs/diagrams/map.refs.json`. Read the `REVIEW` list of `map_check.py`, then set line 1 (map-project, Refresh step 4). No tool writes that pin, and no verdict changes.
- **The `REVIEW` count of `map_check.py`** reads `of which cited by the map: D directly, U under a cited directory`.
- **What declares a requirement.** A line declares its first id only when a marker comes before it: a list item, a heading, a table row or `**`. A paragraph that starts with an id declares nothing. `STANDARD.md` lists the markers.

Can turn red when you move:
- **`specs/INDEX.md` is stale**, because a paragraph that starts with an id no longer counts in the FR column. Run `spec_index.py --root .` and commit the index.
- **An `NNN/FR-xxx` citation in code becomes `dead`**, or **a `## Fixes` line becomes a lint error**, when it cites an id that only such a paragraph declared. Cite the feature that really declares the id.

## 0.16.1

- **The workflow gate needs no secret**, because this kit is public. It checks out the kit at its tag with the workflow's own token.
- **`STANDARD.md`:** the S01 row escapes its `|`, so GitHub no longer cuts the row.

Nothing turns red; the gate template is otherwise the one of 0.16.0.

## 0.16.0

The first public version.
