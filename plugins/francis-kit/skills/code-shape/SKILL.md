---
name: code-shape
description: Rules that keep code simple and each part responsible for one thing (SOLID, KISS, no over-engineering), written so a reviewer can check them. Use when writing or reviewing code, when planning a feature's structure, and before opening a pull request.
---

# Code shape

Build the simplest thing that meets the spec, in the shape the project already uses. "Simple" and "clean" are not checkable; the rules below are.

A project's own skills and constitution add rules for its stack (where business logic lives, how modules talk). On the same question, the project's rule is the one to follow.

## Rules

1. **Follow the pattern that is there.** Before adding a class, a folder or a helper, find how the project already does the same kind of thing and do it that way. A new pattern needs a sentence in the pull request saying why the existing one does not fit.
2. **No abstraction before the second use.** No interface, base class, factory, strategy or generic helper for one caller. Write the direct code; extract when a second real caller arrives. Exception: the project's convention already requires the seam (for example a repository protocol per table).
3. **Nothing the spec did not ask for.** No option, flag, config key, hook or "future" parameter without a requirement behind it. Unused is deleted, not kept "just in case".
4. **One reason to change.** A class or module does one job. Business rules do not live in controllers, routes, UI components or migrations; they live where the project keeps them. If describing a function needs "and", split it.
5. **Depend on what is stable.** High-level rules do not import low-level detail directly when the project has a seam for it. Do not reach into another module's internals: use what it exposes.
6. **A new dependency is a decision.** Adding a library needs one line in the pull request: what it replaces and why writing it is worse. Before installing, open its registry page and check the name and its history; pin it in the lockfile (`security`, rules 11 to 15).
7. **Small change, small diff.** A fix touches the lines that are wrong. Renames, reformatting and "while I was here" go in their own commit or stay out.
8. **Errors are handled where something can be done about them.** No `catch` that swallows, no default that hides a missing value. If nothing can be done, let it fail loudly.

## The break check

A test that cites a rule does not show that it guards it. The break check does: change the code of a risky rule on purpose so that the outcome of a worked example (`write-spec`, "Rules for a requirement") is wrong, and run the tests that cite the rule to see them fail.

- The session that builds a risky rule with worked examples makes it in a scratch copy before the feature is `Built`, until the test of each example has failed once on the example's expected value. One break may make several tests fail.
- A failure from anything else, such as a syntax error, proves nothing.
- Where every test stays green, either the break did not reach the rule and another is made, or the test does not guard it and is corrected.
- Where the rule is a changed requirement, a test that failed on the code before the change on its example's expected value has failed once: no break is made for that example, and that run is its output in the pull request. An example that passed there still needs a break.
- It is made once, before the feature is `Built`, and again only when the review of stage 5 changes the rule's code or its test.
- It runs only the tests that cite the rule. No commit, no test of the suite and no step of CI holds it.
- The pull request holds, for each risky rule with worked examples, what was changed, the command and the lines that show each failure.

## The test of a changed requirement

A changed requirement is one listed under the `## Modified` of a feature, or one whose text changed in a spec already approved (`STANDARD.md`, convention 1). The code before the change is the code as it stood just before the first commit that builds the new text, on the same branch or not.

For each result a changed requirement changes, a test fails on the code before the change and passes on the code after it, whichever id it cites.

- The failure is on the result the change altered. A failure from anything else, such as a name the old code does not have, proves nothing.
- The run on the code before the change is made in a scratch copy.
- Where that code cannot make the test fail for that reason, because it already did what the new text says or lacks what the test calls, change a scratch copy of the new code to do what the old text asks for, and show the test failing there instead.
- Where the code has no test to add one to, a command that shows the result, run before and after, stands for the test (`find-cause`, rule 6).
- The pull request holds, for each such result, both runs of that test: the command and the lines that show the failure, then the pass, and what was changed where a scratch copy of the new code was used.

No failing run is needed in two cases, each named in the pull request with its reason:

- a change of words only: no case exists in which the old and the new text ask for a different result;
- no code was built from the old text yet: the requirement is tested like a new one.

The tests that are already there:

- One that fails because it asserts the old text is corrected to the new text and named in the pull request.
- One that fails for another reason is a failing test: `find-cause` applies.
- One that still passes needs no edit because its requirement changed.
- One that proves only a requirement listed under `## Removed` is deleted and named in the pull request.
- The first and the last follow an approved change of the spec and are not made so that a run passes: `find-cause`, rule 9, does not forbid them.

## Before opening a pull request

State these in the description. They are counts, not opinions:

- New files, new classes or modules, and new dependencies, next to the number of requirements the change implements.
- Every new abstraction (interface, base class, generic helper) and its callers today. One caller: say which convention requires it, or remove it.
- Anything added that no requirement names.

Paste the output of the break check there too, for each risky rule with worked examples, and the two runs of each changed requirement or the reason it needs none.

## Review questions

The clean-context review (stage 5 of the loop) answers these with file and line, in addition to "the 3 places most likely wrong":

1. What can be deleted while every test still passes? Try the two most likely candidates in a scratch copy, never in the working tree, and report the result. Which risky rule with worked examples has no output of a break check in the pull request, or a test whose values are not those of its examples? Which changed requirement has neither its two runs in the pull request nor a reason there that holds, and which of the failures shown is not on the result the change altered?
2. Which new abstraction has one caller?
3. Where does a business rule sit in a controller, a view or a migration?
4. Which existing pattern in this repository does the change ignore?
5. Which option, parameter or branch is not required by the spec?

A finding of excess is fixed by removing code, not by adding a comment that explains it. More new abstractions than requirements implemented is a finding by itself.

A fix of a finding that changes what the code does in a case a term or a requirement of `spec.md` describes (narrower, wider or new) changes that text in the same pull request, with the owner's answer under Decisions. Left for later, the gap is found only at close, where the owner has to choose a side for code already released.
