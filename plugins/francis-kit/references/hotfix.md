# A hotfix: from the harm to the full run

For a system in use that is broken, in every project, with `full_run` on or off. A session and a person follow this page; no script knows a hotfix.

- **The one who decides** is the owner, or the deputy: the one person the project names under `hotfix_deputy` in `.claude/kit.yml`.
- **The quick tests** are the test that shows the fault and those the one who decides names.
- **The yes** is the answer of the one who decides to the question of step 7.

## Is it a hotfix

A hotfix is work that only repairs a system in use that is broken, or where money, data or access is at risk now. A change of behaviour beyond the repair is not one. Any other work goes to its lane in `STANDARD.md` ("Three lanes, by the size of the work").

## During

1. Name the one who decides.
2. Note times and commands as you go, in the `history.md` where `STANDARD.md` keeps incidents.
3. Stop the harm first, by a rollback or a switch turned off (`find-cause`, rule 1).
4. Where that does not restore the system, start from the released code, not from the head of the development branch, and make the smallest change that does, with no refactoring and no other work in it.
5. Have the change reviewed where `flow` asks for the review of a fix, as for money, permissions or numbers.
6. Run the quick tests, and commit.
7. Ask the one who decides for the yes.
8. Add the hotfix line to `docs/OWED.md` in a commit that changes nothing else.
9. Release, without waiting for the release check.

Steps 4 to 9 are for a fix: a rollback or a switch turned off that restores the system goes from step 3 to "Right after".

- The yes answers a question of its own that names the change and the commit, and the project where the repository holds several, and says that the full run is missing.
- Where even the quick tests cannot run, the hotfix goes out only on a separate yes to a question that says that no test ran.
- The deputy's yes also covers the merge of that one hotfix where merging deploys.
- With neither the owner nor the deputy within reach, only a rollback to a version that already ran or a switch turned off is made, the merge of that rollback included, and no new code goes out.
- The cause is stated before the fix (`find-cause`, rule 3), as far as it is known; finding it in full and the search of rule 10 may wait for "Later". The line under `## Fixes` and the quoted requirement are those of any fix (`STANDARD.md`, "A fix belongs to a feature").
- Data already damaged is listed, and is corrected only as a step apart from the fix, after a yes of its own that only the owner gives.

The hotfix line is a line of kind `run` (`STANDARD.md`, "What is owed") with three parts more: `commit`, `yes` (who gave it and the date) and `tests` (the quick tests that passed, or the words `no test ran`). Its `why` is the reason of the hotfix. It is evidence and not a signature.

```
- run: the full run of the hotfix of the double fee
  - why: members were charged twice, and the version before did the same
  - who: Ann
  - written: 2026-12-23
  - closes: a full run that passed on the released code or on later code that holds the fix
  - commit: 1a2b3c4
  - yes: Ann, 2026-12-23
  - tests: tests/test_fee.py
```

## Right after

1. Check the repaired behaviour on the released system.
2. After a fix, see that it and its line are also on `release.pr_target`, so that the next release does not lose them.
3. After a rollback or a switch turned off, add at once a line of kind `proof` to the list for a faulty change that is still on `release.pr_target`, closed when it is taken out or fixed there.
4. After a fix, make the full run on the released code: with the run command (`references/full-run.md`) where the project has `full_run: true`, otherwise by running each `test` entry and pasting the result. Once it passed, move the hotfix line under `## Closed` in the next change, with a part `closed` that names the run; it is never deleted.
5. Where it fails, tell the owner at once, who chooses to roll back or to fix further, while ordinary releases wait; a further fix that is urgent is a hotfix again.

## Later

- Find the cause in full (`find-cause`).
- Make a proper fix where the hotfix was a patch.
- Say why the tests missed the fault.
- Look for the other places where the cause holds, and record them where `find-cause` rule 10 says, not in the list.
- Add a line to the list for what else is not done at once.
