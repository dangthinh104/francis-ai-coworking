# francis-ai-coworking

A Claude Code plugin, `francis-kit`, for building software with Claude across several projects. It gives every project the same layout and the same way of working, and it ships a doctor that checks a project against that layout.

The kit is built on spec-driven development:

- A change of behaviour starts as a short spec, about 3 to 12 requirements.
- Only a person approves a spec.
- A feature moves through `Draft → Approved → Built → Released → Closed`. Once closed, it is merged into a living spec of what the system does today.

What changed in each version, and what can turn a gate red when you move to it: [`CHANGELOG.md`](CHANGELOG.md).

The kit grew out of four real projects, and each rule in it comes from a mistake an agent made in one of them.

It relies on three things it does not ship:

- [Claude Code](https://claude.com/claude-code).
- [Spec Kit](https://github.com/github/spec-kit), whose commands write `plan.md` and `tasks.md`.
- Python 3.9 or newer, with git and PyYAML, for the scripts.

### Spec Kit and OpenSpec

The kit's living spec works like that of [OpenSpec](https://github.com/Fission-AI/OpenSpec). A feature lists what it adds, modifies and removes, and closing the feature merges that into `specs/_living/<capability>/spec.md`, the description of what the system does today. OpenSpec does the same with the delta specs of a change folder, merged when the change is archived. Anyone who knows OpenSpec will recognise the model.

The kit does not use OpenSpec for two reasons:

- It was built on Spec Kit, whose commands already write the plan and the tasks and build from them. The delta sections are a convention inside a Spec Kit feature, not a second tool.
- Its value is the checks, not the spec format: the doctor's rules S01 to S23, the audit of `CLAUDE.md` against what git once held, the check that a project's tests run on pull requests, and the gate that runs them on every pull request or push. Those would work the same with another spec tool underneath.

One more skill is optional: [archify](https://github.com/tt-a1i/archify), which draws a project's diagrams for `map-project`. Install it on its own. Without it, a session asked for a diagram says so and stops. Checking a diagram (`cite_refs.py`) needs only the kit.

The business document (`business-doc`) needs [archify](https://github.com/tt-a1i/archify) and node 18 or above to write its pages, and nothing beyond the kit to be read or checked. The kit was tested with archify 3.3.4 and 3.3.5; below 3.3.4, or where the version cannot be read, the preflight and the refresh warn and go on. Archify installs and updates with the command its site publishes, `npx -y skills@latest add https://archify.si --skill archify --skill archify-pr --agent claude-code --global --copy --yes`, which runs third-party code from npm; the skill shows it and runs it only after your own yes, never at a close.

| Work on the business document | Needs |
|---|---|
| Writing the pages (the `business-doc` skill) and refreshing them (`refresh.py`) | archify and node 18 or above |
| Reading the rendered HTML, the check (`business_check.py`), the doctor's S21 and the gate | neither archify nor node |

## Install

In Claude Code:

```
/plugin marketplace add dangthinh104/francis-ai-coworking
/plugin install francis-kit@francis-ai-coworking
```

Or let the scaffold write the keys into a project's `.claude/settings.json`, so every collaborator gets the plugin:

```json
{
  "extraKnownMarketplaces": {
    "francis-ai-coworking": { "source": { "source": "github", "repo": "dangthinh104/francis-ai-coworking" } }
  },
  "enabledPlugins": { "francis-kit@francis-ai-coworking": true }
}
```

The plugin's hooks run through `sh` and need `python3` or `python` on the `PATH`: on Windows, Git Bash and a Python that runs. Without them the hooks check nothing and say nothing; see "Known limits".

## Updates

Claude Code does not update a plugin from this marketplace by itself until you turn that on: auto-update is off by default for third-party marketplaces.

- **Turn on auto-update:** run `/plugin`, open the **Marketplaces** tab, select `francis-ai-coworking`, and switch auto-update on. A new version is fetched in the background, and loads at your next launch or after `/reload-plugins`.
- **Update now:** run `claude plugin marketplace update francis-ai-coworking`, then `claude plugin update francis-kit@francis-ai-coworking`, then start a new session.
- **Be told of a release:** on GitHub, use **Watch → Custom → Releases** for this repository. Each version has a release page, and its section in [`CHANGELOG.md`](CHANGELOG.md) says what can turn red when you move.

A project's gate does not follow the plugin: it checks out the kit at the tag it pins, and moves only when you write the gate again (`kit_scaffold.py --repo . --gate`).

## Start

- **A new project:** ask Claude to run the `kit-init` skill.
- **A project that already has its own specs, docs or process:** ask for `kit-adopt`. It measures the gaps first, records each gap it cannot close yet as debt with the step that removes it, and closes the gaps one small pull request at a time.
- **At the start of any session:** use the `flow` skill. It says which stage the work is at and what proves that stage is finished.

By hand:

```bash
K=<this repo>/plugins/francis-kit/skills/kit-init/scripts
python3 $K/kit_scaffold.py --repo . --dry-run     # what would be created
python3 $K/kit_scaffold.py --repo .               # profiles: laravel-vue, python, generic
python3 $K/kit_doctor.py --repo .                 # PASS, GAP, DEBT or SKIP for each rule
python3 $K/kit_gate.py --repo .                   # every check, and one verdict line
```

On Windows, where `python3` is often not found, use `python`.

## The standard in one screen

The full text, with rules S01 to S23, is in [`plugins/francis-kit/STANDARD.md`](plugins/francis-kit/STANDARD.md).

```
CLAUDE.md                            short: hazards, rules, where to read next
.claude/kit.yml                      facts about this project, nothing else
.claude/skills/<domain>/SKILL.md     home of the rules for one domain
.specify/memory/constitution.md      non-negotiable principles
specs/NNN-slug/spec.md plan.md tasks.md history.md
specs/_living/<capability>/spec.md   what the system does today
docs/ARCHITECTURE.md                 the map, 200 lines at most
docs/diagrams/map.refs.json          anchored citations for the map
.github/workflows/kit-gate.yml       the gate, on pull requests
.githooks/pre-push                   or the gate at each push
```

Work comes in three lanes:

- **Fix:** a fix that does not change behaviour needs no spec, only a ticked line under `## Fixes` in the feature that owns the behaviour.
- **Spec:** a change of behaviour is one feature.
- **Split:** anything larger is split into at most five features behind one page of intent.

## What is inside

| Type | Name | Purpose |
|---|---|---|
| Skill | `flow` | The loop, and how to find the current stage |
| Skill | `kit-init` | A new project on the standard |
| Skill | `kit-adopt` | An existing project onto the standard, gap by gap |
| Skill | `write-spec` | A request into a spec: the lane, one round of questions, a lint, stop at Draft |
| Skill | `map-project` | An architecture map whose citations can be checked |
| Skill | `business-doc` | Pages for readers who do not code, each step and rule citing its requirement and its code, a check of them, and a refresh between closes |
| Skill | `close-feature` | After a release: merge the spec into the living spec, trim comments, write the business document again; or, asked for a survey, list what stands in the way of several closes and change nothing |
| Skill | `find-cause` | Before a fix: show the failure, state the cause with its evidence, look for the same cause elsewhere, stop after three failed fixes |
| Skill | `code-shape` | Checkable rules for simple code |
| Skill | `comment-discipline` | Five rules for comments, and citations of requirements in code |
| Skill | `security` | Input, permissions, secrets, files; adding a package that really exists |
| Skill | `ui-copy` | Words a user reads, in the user's language |
| Skill | `design-direction` | A visual direction before interface code |
| Skill | `shrink-claude-md` | A long `CLAUDE.md` into a short one, block by block, approved by the owner, then verified |
| Skill | `cleanup` | Remove clutter in a scoped area |
| Agent | `spec-writer` | Drafts one spec; never approves |
| Agent | `spec-reviewer` | Reads a spec cold before a person approves it |
| Agent | `project-mapper` | Writes the map in a clean context |
| Agent | `feature-closer` | Closes a released feature in a clean context |
| Agent | `repo-janitor` | Cleans one scoped area |
| Hook | `guard.py` | Before an Edit or Write makes a spec Approved: a permission prompt, never a refusal |
| Hook | `commit_guard.py` | Before a `git commit` through Bash records an approval or a changed approved requirement: a permission prompt, never a refusal |
| Hook | `commit_report.py` | After a Bash call whose commits record an approval or a changed approved requirement with no prompt: a message to the session and to the person; the commit stays, never a refusal |

## The gate in each project

A project chooses one gate, and the scaffold writes it:

- **A workflow** (`.github/workflows/kit-gate.yml`), on GitHub-hosted runners or on a runner of the project's own.
- **A `pre-push` hook** (`.githooks/pre-push`), for a project where no runner can run it.

Both check out this repository at the commit of the tag of the kit version that wrote them, and run `kit_gate.py`. The file names the commit and keeps the tag beside it: `ref: <commit>  # v<version>`, or `KIT_COMMIT=` beside `KIT_REF=` in the hook. A project moves to a newer kit by running `kit_scaffold.py --repo . --gate` again with that version. The doctor reports a gate that pins an older kit as a gap until it moves.

Neither gate needs a secret: the kit is public. The workflow does not start on pull requests from a fork or from Dependabot.

The gate runs the kit at the commit its file names, so a tag moved later does not change what it runs. The version beside the commit is checked by the gate itself: the doctor it runs is the kit at that commit, and it reports a pin whose version is not its own. The tags of this repository are still never moved: a fix is a new version.

Writing a gate reads the source over the network, with read access to it: the scaffold runs `git ls-remote` on this repository, or on what `git config kit.gateSource` names, with no prompt and 60 seconds at most, and writes nothing when it cannot read the commit of the tag. A cache of the hook named by a tag (`.git/kit-gate/v<version>`, before 0.18.0) is no longer used and may be deleted.

When a project moves to a newer kit, it writes its gate again before it records a second deviation on a rule. The gate runs the doctor of the version it pins, and an older doctor reports that entry as listed twice.

## Known limits

- The doctor checks structure, not truth. It cannot tell whether a `Released` feature really shipped, or whether the living spec is right. Review and the `feature-closer` agent cover that.
- The gate does not run a project's tests.
- S19 checks that the tests run on pull requests, and it does this by reading the workflow files under `.github/workflows` word for word. A project whose CI is elsewhere records S19 as debt.
- The `pre-push` gate guards the author's clone, not the release: `git push --no-verify` skips it, and a merge in GitHub's web interface is not judged.
- The plugin's hook raises a permission prompt before an Edit or Write adds an `Approved` Status line to a `specs/NNN-*/spec.md` that did not hold one. The prompt is a confirmation, not the approval: the approval is still the person's yes to the question that names the feature, its number of requirements and that no open question is left (`STANDARD.md`, Status). The hook asks and never refuses or allows; where it fails while checking a spec, it asks and names the error.
- **What the hooks do not see.**
  - With no Python, or a plugin root that does not lead to `hooks/guard.py`, `hooks/commit_guard.py` and `hooks/commit_report.py`, nothing is checked or reported and nothing says so.
  - A spec written through Bash or PowerShell (`sed`, `echo >`, `Set-Content`) is not seen when it is written, nor one written by NotebookEdit. A second hook raises a permission prompt before a Bash call that holds the words `git` and `commit`, when the index or the working tree of the repository of the current directory, or of one the call names after `cd` or `-C`, holds a spec that becomes Approved, Built or Released, or a changed requirement or success criterion of a spec that already is; that prompt too is a confirmation, not the approval.
  - MultiEdit is not matched: in a Claude Code version that still has it, it is a way around the hook.
  - The path rule reads the path as text, so an alias of a spec's path is not recognised and raises no prompt: on Windows a trailing dot (`spec.md.`), a stream name (`spec.md::$DATA`), an 8.3 short name (`SPEC~1.MD`); on any system a symlink (on Windows also a junction) that leads to the spec.
  - A line the person writes in their own editor raises no prompt, and that line is the approval. A subagent's write is asked like any other, because the input does not say it comes from a subagent; the prompt's reason says it is not an approval.
  - A Status line the kit does not read (indented, or in front matter, a closed fenced block, a code span or an HTML comment) raises no prompt.
  - On Windows without Git Bash, what happens to the hooks' commands is unverified.
  - In `dontAsk` mode Claude Code refuses whatever would prompt, so the prompt becomes a refusal; what `bypassPermissions`, `acceptEdits` and plan mode do with it is unverified, and a `deny` rule in the settings still wins.
  - No hook of the plugin can be turned off on its own: disabling the plugin, or setting `disableAllHooks`, turns them all off.
  - The hook before an Edit or Write sets no timeout, so Claude Code's default of 600 seconds applies to it. The hook before a Bash call, and the report after it, each set a timeout of 10 seconds. When a hook's timeout runs out, Claude Code cancels it, discards its output and lets the call continue through the normal permission flow, so the edit or the commit goes ahead with no prompt, and after a Bash call nothing is reported (Claude Code's hooks reference, "Common fields" and "Block the action when a hook fails").
- **What the hook before a commit does not see.**
  - A session without the plugin installed runs no hook; S20 at the gate reads what it committed.
  - A spec written and committed in the same Bash call (`sed -i ... spec.md && git commit -am x`) raises no prompt: the hook reads the spec before the call writes it.
  - A repository named through a variable (`cd "$S" && git commit`) is not judged, only the current directory and the plain paths after `cd` or `-C`; a relative path after an earlier cd (`cd a && cd b`) is read from the current directory, not from `a`.
  - `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `--git-dir` and `--work-tree` are not read.
  - A commit run through the PowerShell tool is not seen: only Bash is matched.
  - A commit whose text does not hold the words `git` and `commit` is not seen: an alias such as `git ci`, a script or a `make` target that commits, the person's own terminal or editor; nor are `git rebase`, `git merge`, `git cherry-pick`, `git revert`, `git am` and `git stash`, unless the text also holds the word `commit`.
  - The index and the working tree are read together and every repository the text names is judged, so an unstaged change to a spec, a change in a repository the commit does not touch, or a false hit such as `git log --grep commit` asks while a change to confirm is waiting.
  - A spec set to Approved by an Edit gets a second prompt when it is committed: the hooks keep no memory between calls.
  - Where the manifest cannot be read (no PyYAML), the repository root is the one project root, so the specs of a monorepo's projects are not judged.
  - A renamed spec directory has no earlier version, so renaming an approved spec asks as an approval and a changed requirement in the same commit is not named as one.
  - A spec with two Status lines reads as having none, as it does for S20.
  - A deleted spec file, and every change under `specs/_living/`, raises no prompt.
  - A Status line the kit does not read raises no prompt from either hook.
  - Nothing checks who answers the prompt, and a line under Decisions written by a session is not checked against the person's words.
  - Python is started before every Bash call, as before every Edit and Write; a call without the words `git` and `commit` then starts no git and loads none of the kit's modules.
  - A timeout, the permission modes, Windows without Git Bash, no Python and `disableAllHooks` apply to both hooks before a call, and to the report after it, as said above.
- **What the report after a Bash call does not see.**
  - The report runs after the call, so it cannot undo a commit or a push the call made; it does not reset, amend or revert anything.
  - A call that leaves no record gets no report: a commit whose text does not hold `git` and `commit` (`git ci`, a script, a `make` target), a session without the plugin, a call where the hook before it ran out of time or failed before writing, a `HEAD` that cannot be read, and a record that cannot be written. S20 at the gate reads what they committed.
  - A repository named through a variable, or reached only by a `cd` of the call that the hook before it does not read (`cd "$S" && git commit`), has no entry in the record, so its commits are not reported, though the report's `cwd` may have moved there.
  - A commit run through the PowerShell tool is not reported: only Bash is matched.
  - A Bash call that runs in the background, by `run_in_background` or because Claude Code moved it there, may not be reported: when the hook after it runs, compared with its commit, is not documented.
  - A call cancelled with `Esc`, and one whose prompt the person declined, get no report: the hook after the call does not run, and the record stays until a later record deletes it after 24 hours. A turn ended with `Ctrl+Enter` lets the call finish and its hooks after it run, and Claude Code kills such a hook after 10 seconds, as it does when the report's own timeout runs out; its output is then discarded.
  - Two Bash calls in parallel in one repository record the same `HEAD`, so each report may name the commits of the other.
  - Work not on the same line of history is not reported: where neither the recorded commit nor its first parent is an ancestor of `HEAD` after the call (a checkout, a switch, a reset, a rebase), nothing is reported for that repository, nor for a `--amend` of a repository's first commit.
  - After a commit made with `--amend`, the commits are judged from the first parent of the recorded commit, so an item the recorded commit already held is named again; so is one after a `git reset --soft HEAD~1` followed by a commit.
  - Commits brought in by a fast-forward pull, or a checkout of a branch that descends from the recorded commit, are on the same line and are reported as if the call had made them.
  - Only the first parent is followed: a merge commit is not judged, nor a commit reached only through a merge's other parents, even one the same call made on a branch it then merged with `--no-ff`; S20 at the gate reads those.
  - A call that makes more than 50 commits in one repository has none of them judged, and the report says so.
  - A push in the same call to the branch that pull requests target (`release.pr_target`) is named by no gate, since S20 judges only commits not yet on that branch; the report says so.
  - An item the prompt before the call asked about is left out, whatever the person answered and whatever the commit then recorded for that feature or id, except a spec first committed past Draft.
  - After a prompt that could not check, the report names nothing for that call's repositories: the person was just told that the commit could not be checked.
  - A record directory that is a link, or on POSIX belongs to another user, is not used, so nothing is recorded or reported. On Windows its owner is not checked and it takes the permissions of the user's temporary directory, so a `TEMP` or `TMP` that names a shared directory leaves the records readable by others there.
  - Where Claude Code delivers the report's two texts for a call made by a subagent is unverified.
  - Python is started after every Bash call, as before it; a call with no record then starts no git and does not load `kit_spec`.
  - What the hook before a commit does not see in a spec applies to the report as for the hook before: a manifest that cannot be read, two Status lines, a deleted spec, a Status line the kit does not read, `GIT_DIR` and its kin, no Python, Windows without Git Bash, `disableAllHooks` and who answers. A renamed spec directory has no base version, so it is reported as first committed.
  - A list longer than 10,000 characters is cut, so a call that commits very many items names only the first of them and how many are left out.
- The other rules that hold within a session are in the skills, not in a hook. No gate can check them.
- The test suite needs the full git history. On Windows without the symlink privilege, the tests that create a symlink are skipped one by one. A run that skipped more tests than it ran exits 1.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q
```

`sh local-check.sh` runs the suite here, and on Linux with Python 3.9 and 3.12 in Docker.

The kit is developed in a private repository. This copy is published at each release, without history and without the specs and fixtures that came from private projects. Tests that need those files are left out of this copy.

## Author

Francis Dang, [francisdang.com](https://francisdang.com).

## License

MIT. See [`LICENSE`](LICENSE).
