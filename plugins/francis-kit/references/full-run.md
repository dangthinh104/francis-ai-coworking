# The full run: a record that the whole suite passed on the released code

The release check asks about a project with `full_run: true` in `.claude/kit.yml` and about no other. The run command, its records and the report on a change hold for every project, on or off. A project that is off is asked for nothing before a release, and a step that runs the run command does not count on S19 for it.

```bash
python3 "<kit>/skills/kit-init/scripts/full_run.py" --repo <git root> --project <name>      # the run command
python3 "<kit>/skills/kit-init/scripts/release_check.py" --repo <git root> <commit>         # the release check
python3 "<kit>/skills/kit-init/scripts/change_report.py" --repo <git root>                  # the report on a change
```

A record is evidence and not a signature: whoever can push to the repository can write one.

## The run command

It runs every `test` entry of the project with `sh` from the project's root, those after a failed one too, and exits 0 only when each exited 0. On Windows the shell is the one git was installed with. An entry reads no input.

The record is a git note on the tree of `HEAD`, on the ref `refs/notes/francis-kit/full-run`. Two commits with the same content have the same tree, so a record made on a branch holds for its merge into a target that had not moved. It holds the project, the tree, the commit, each entry with its exit status and the version of its program, the duration, the system, the time, the writer and the address of the CI run.

- Commit first. A changed file, or an untracked one that is not ignored, stops the run before the first entry. One that appears during the run, a `HEAD` that moved and a run that was stopped leave no record.
- A manifest in which S01 reports a gap, also in another project, starts no entry: an entry it names may exit 0 when its tests fail. The folder of each project has to be there, so a sparse checkout that leaves one out is such a gap.
- Where the tree has a record that passed, the command names it and runs nothing. `--again` runs it all the same.
- The record is shared through `origin`, and the records of others are kept. Where that fails the command says so and exits 1; run it again without `--again` to share the record, nothing is run a second time where it passed. The push runs the project's `pre-push` hook as any push does, and a hook that refuses it leaves the record unshared, with all that git and the hook said shown; a push the remote refused without naming a hook or a rule is tried again, up to eight times, and the hook runs each time; the run command does nothing when that hook calls it with the environment the hook was given. Without a remote `origin` the record stays in the repository.
- The version reads `not read` where the program gives none, and where it is a script git tracks in the project, which might run the tests when asked.
- What git does not show, the run cannot see: a file marked `skip-worktree` or `assume-unchanged`, an ignored file, a submodule that was never checked out. Where the root of a project is itself a submodule, the release check does not see its `docs/OWED.md`.
- An entry that leaves a program running in the background is recorded when the entry itself ends. A run that is stopped may leave the program of its entry running.

## The release check

It fetches the records from `origin` and says for each project that is on `passed`, `failed`, `no record` or `could not read`, with the records below it. The same tree with a record that failed and one that passed is `passed`, and the failed one is shown too. It exits 0 only when at least one project is on and each that is on is `passed`, and no open line of `proof`, no closed one without its part `closed`, and no text that is not in the form of the list, under `## Closed` too, stands in the project's `docs/OWED.md` as the commit holds it (`STANDARD.md`, "What is owed"). It names each such line.

Ask it about the commit before the release (`flow`, stage 6). A remote that does not answer within two minutes gives `could not read`. The check stops nothing by itself: the project decides what waits for its exit status.

## The report on a change

It says for each `test` entry of each project whether it already passed on this content, whether the change reaches it, or whether it is to run. The change is every file that differs between the commit where `HEAD` left the base (`release.pr_target`, or the branch `--base` names) and the working tree, also what is not committed. The answers:

- `passed`: a record holds the entry with exit status 0 on a content in which every file of the entry was what it is now. The record says on which system; whether another system or other packages matter is for the reader.
- `not reached`: files changed against the base, and none of them is a file of the entry. It does not say that the entry passes.
- `to run`: every other case.

It also names the features the change reaches, at least: those a changed file cites (`012/FR-003`) and those whose `plan.md` or `tasks.md` names a changed file. The last full run that passed is given with its distance in commits. It fetches the records first; `--offline` leaves that out. It starts no entry and changes no file, and exits 0 whatever the answers are, or 2 where it cannot be made.

The report is no reason to leave a test out of a run, of a pull request or of a release: every entry still runs where it ran before.

What an entry reads stands in two keys of the project in `.claude/kit.yml`:

```yaml
    test:
      - cd api && composer test
      - cd web && npm test
    reads:
      - test: cd api && composer test     # an entry above, word for word
        paths: [api, specs]
      - test: cd web && npm test
        paths: [web, api/openapi.json]
```

A second key, written beside `reads` as `read_by_none: [docs]`, holds the paths no entry of the project reads.

- Start with `reads` alone. A file that no item names then counts for every entry, so a change of it asks for a run of them all: that costs time and makes no answer wrong.
- Put a path under `read_by_none` only after a search of the tests, and of the scripts they call, found no use of it. Once an entry reads a file there, the answer for that entry can be wrong.
- The report prints the files left out by `read_by_none` beside `passed` and `not reached`, on a line of their own, the first five by name and the number of the others: look at them. `git diff --no-renames --name-only`, with the commit of the pass, names every tracked file that changed since; beside `not reached`, give it the commit that stands after `left at` in the first line.

How a path counts:

- A path is a file or a directory from the top of the git repository, also in a project with another `root`, with no pattern in it. The longest path decides: `api/notes` under `read_by_none` takes that directory out of `api`.
- A file no item names counts for every entry, and so does `.claude/kit.yml`. An entry without an item reads all but `read_by_none`. Without the two keys every changed file reaches every entry.
- An item lists every path the entry reads, also one that the item of another entry names, a file it reads as data (a specification, a document, a source it checks as text), and the sources of what another entry builds for it. A path that is missing from one item and stands in another makes the answer wrong: the report prints such files as left out, so look at them.
- Leave an entry out of `reads` when it is not known for sure what it reads.
- The report does not see a file git ignores, such as `.env` or an installed package. The lock file is what it sees of the packages. It reads a file marked `skip-worktree` or `assume-unchanged` all the same, so such an edit gives `to run` although `git status` is clean. A file a sparse checkout left out, and a submodule that was not checked out, count as they were committed. Two contents that git takes for the same are the same here: other line ends under `core.autocrlf`, a name that differs only in case on Windows.

## In CI

A CI job needs `contents: write` to share the record; a pull request from a fork never has it. Check the kit out beside the project and not inside it, where git would show it as an untracked directory and no record would be written.

```yaml
permissions:
  contents: write
steps:
  - uses: actions/checkout@v5
    with:
      path: project
  - uses: actions/checkout@v5
    with:
      # repository, ref and, where it has one, token: as the step of kit-gate.yml that checks out the kit
      path: kit
  # Python with PyYAML, and what the project's tests need
  - run: python3 ../kit/plugins/francis-kit/skills/kit-init/scripts/full_run.py --project <name> --again
    working-directory: project
```

Such a step, on pull requests to `release.pr_target`, also counts on S19 (tests run on pull requests) for every entry of the project. The rule reads it as `python3` or `python`, the path, `--project <name>`, `--again` and nothing else but `--repo <directory>`.

- Without `--again` a step that finds a record that passed starts no test, and whoever can push can have written that record. So S19 does not count a step without it.
- Where a run in CI fails on a tree that also has a record that passed, the release check still answers `passed`, and shows the failure below it only where that run could share its record. Look at a red run in CI before the release.
