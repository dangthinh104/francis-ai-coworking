# The full run: a record that the whole suite passed on the released code

For a project with `full_run: true` in `.claude/kit.yml`. For every other project nothing here applies.

```bash
python3 "<kit>/skills/kit-init/scripts/full_run.py" --repo <git root> --project <name>      # the run command
python3 "<kit>/skills/kit-init/scripts/release_check.py" --repo <git root> <commit>         # the release check
```

A record is evidence and not a signature: whoever can push to the repository can write one.

## The run command

It runs every `test` entry of the project with `sh` from the project's root, those after a failed one too, and exits 0 only when each exited 0. On Windows the shell is the one git was installed with. An entry reads no input.

The record is a git note on the tree of `HEAD`, on the ref `refs/notes/francis-kit/full-run`. Two commits with the same content have the same tree, so a record made on a branch holds for its merge into a target that had not moved. It holds the project, the tree, the commit, each entry with its exit status and the version of its program, the duration, the system, the time, the writer and the address of the CI run.

- Commit first. A changed file, or an untracked one that is not ignored, stops the run before the first entry. One that appears during the run, a `HEAD` that moved and a run that was stopped leave no record.
- Where the tree has a record that passed, the command names it and runs nothing. `--again` runs it all the same.
- The record is shared through `origin`, and the records of others are kept. Where that fails the command says so and exits 1; run it again to share the record, nothing is run a second time where it passed. The push runs the project's `pre-push` hook as any push does, and a hook that refuses it leaves the record unshared, with all that git and the hook said shown; a push the remote refused without naming a hook or a rule is tried again, up to eight times, and the hook runs each time; the run command does nothing when that hook calls it. Without a remote `origin` the record stays in the repository.
- The version reads `not read` where the program gives none, and where it is a script git tracks in the project, which might run the tests when asked.
- What git does not show, the run cannot see: a file marked `skip-worktree` or `assume-unchanged`, an ignored file, a submodule that was never checked out. Where the root of a project is itself a submodule, the release check does not see its `docs/OWED.md`.
- An entry that leaves a program running in the background is recorded when the entry itself ends. A run that is stopped may leave the program of its entry running.

## The release check

It fetches the records from `origin` and says for each project that is on `passed`, `failed`, `no record` or `could not read`, with the records below it. The same tree with a record that failed and one that passed is `passed`, and the failed one is shown too. It exits 0 only when at least one project is on and each that is on is `passed`, and no open line of `proof`, or text that is not in the form of the list, under `## Closed` too, stands in the project's `docs/OWED.md` as the commit holds it (`STANDARD.md`, "What is owed"). It names each such line.

Ask it about the commit before the release (`flow`, stage 6). A remote that does not answer within two minutes gives `could not read`. The check stops nothing by itself: the project decides what waits for its exit status.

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
  - run: python3 ../kit/plugins/francis-kit/skills/kit-init/scripts/full_run.py --project <name>
    working-directory: project
```

Such a step, on pull requests to `release.pr_target`, also counts on S19 (tests run on pull requests) for every entry of the project. The rule reads it as `python3` or `python`, the path, `--project <name>` and nothing else but `--repo <directory>` and `--again`.
