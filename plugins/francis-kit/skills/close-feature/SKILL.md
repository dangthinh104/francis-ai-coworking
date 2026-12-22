---
name: close-feature
description: Post-release cleanup for a Spec Kit feature, and a survey that lists what stands in the way of closing several features and changes nothing. Use after a feature is released, when asked to close, archive or finalize a feature, or when asked to survey features before their closes - merges specs/###-feature into the living spec, trims comments, moves history out of the code, and writes the business document again where the project has one.
---

# Close a feature

Run this once per feature, after release; only a survey ("Survey", below) takes several features. A close changes Markdown and comments only, and, where the project has `docs/business/`, the files the `business-doc` skill writes there. It never changes executable lines.

Run it in a fresh session or through the `feature-closer` agent, not in the session that wrote the feature.

## Before anything

The layout and conventions are the standard's (`${CLAUDE_SKILL_DIR}/../../STANDARD.md`): features in `specs/NNN-slug/`, the living spec in `specs/_living/<capability>/spec.md`, the constitution in `.specify/memory/constitution.md`. Commands, tracker and deploy branches are in `.claude/kit.yml`; in a monorepo ask which project entry.

Run `python3 "${CLAUDE_SKILL_DIR}/../kit-init/scripts/kit_doctor.py" --repo "$(git rev-parse --show-toplevel)" --all`. If it names this feature under S04 to S09, as a gap or as debt, stop: the feature is not in standard shape yet and `kit-adopt` comes first.

## Steps

### 1. Preconditions

- Working tree is clean and the current branch is not in `release.deploy_branches`.
- The user named the feature (number or directory) and confirmed it is released. If not, stop and ask.
- The feature's status is `Released`. Anything earlier: stop and say which stage it is in.
- `tasks.md` has no `- [ ]`. Open tasks: list them and stop.
- The `**Status note**:` has no unfinished note: words that say something a requirement or a success criterion of the feature asks for has not been built, run or checked. Where it has one, quote it and stop.

### 2. Reconcile spec with what shipped

Read `spec.md`, `plan.md`, `tasks.md` and the feature's shipped changes. Find them from the ticket id or feature number: the merged pull request, `git log --grep '<ticket id>'`, `git log --grep 'specs/###'`, or the files `tasks.md` names. In a shallow clone deepen first. If you cannot establish what shipped, stop and ask. List every place where shipped behaviour differs from an FR-### or SC-###, numbered. List with them each visible rule (`write-spec`, "Rules for a requirement") that `plan.md` or the code of the feature's shipped change holds and no requirement does, of this spec or of the living spec, with the text the requirement would have, unless a line under the spec's Decisions says that the owner does not want it as a requirement. An order with no rule for a tie holds no tie rule: name it with the order, not as an item of its own. Do not resolve drift yourself: show the list and ask which side is right for each item.

### 3. Merge into the living spec

Read the architecture map first so you know which capability each requirement belongs to.

- Group requirements by capability, not by feature.
- Requirement ids are per feature: cite each as `012/FR-003`.
- A requirement keeps the id it was first given. When this feature changes `005/FR-002`, the living spec still calls it `005/FR-002`; tests that cite it stay valid.
- Added requirement: append. Changed: replace the old text and keep every earlier origin on the line, adding yours: `(specs/005-x, changed by specs/012-y)`. Removed: replace it with one line that keeps every origin the requirement carried, `Removed by specs/012-y (was specs/005-x, changed by specs/008-z)`, so each closed feature is still cited (S11).
- Each requirement ends with its origin: `(specs/012-feature-name)`. The doctor (S11) looks for exactly this string.
- Create `specs/_living/<capability>/spec.md` when the capability is new.
- Do not copy user stories, plans or tasks. The living spec states what the system does today.

### 4. Constitution

Never edit the constitution here. If the feature exposed a rule that belongs there, quote the proposed line to the user and let them run the project's Spec Kit constitution command.

### 5. Comment pass

For every file the feature touched, apply the `comment-discipline` skill:

- Run its audit script first and keep the output: `python3 "${CLAUDE_SKILL_DIR}/../comment-discipline/scripts/comment_audit.py" <files>`.
- Move dated history, logs and measurements to `history.md` in the feature directory, under a heading per topic. Leave a 1-line pointer where the reason still matters.
- Delete comments that describe behaviour the code no longer has.
- If two comments contradict each other, do not guess. Add the pair to the report as an open question.
- Run the audit again.

### 6. Mark the feature closed

Set `**Status**: Closed` in `spec.md`; from here on only its Status lines change. Regenerate the index: `python3 "${CLAUDE_SKILL_DIR}/../kit-init/scripts/spec_index.py" --root <project root>`. Leave the directory in place: Spec Kit derives the next feature number from it. When `tracker.type` is not `none`, close the ticket through the tracker's connector if one is available, else name the ticket for the user to close.

### 7. Lessons

For each correction the user made during this feature, propose one rule line for the skill that owns the domain (`.claude/skills/<domain>/SKILL.md`). A rule that holds for every project is proposed to francis-kit instead. Apply only what the user approves.

### 8. Verify and commit

- Run the manifest's `setup`, `test` and `lint` commands and the doctor again (same command as in "Before anything"), and paste the real output. No output, not done. Name the `ci_only` gates you could not run.
- Paste `git diff --stat` and both audit outputs.
- Two commits: `docs(spec): merge ###-feature-name into living spec` and `chore(comments): trim after ###-feature-name`.
- Do not push or open a PR unless asked. A PR goes to `release.pr_target`; where that branch deploys, say in the description that merging it is a release.

### 9. Write the business document again

Only where the project has `docs/business/`; a project without it closes as above, with no other commit.

- After the close's last commit (the comment pass, or the living spec where the comment pass changed nothing), run the `business-doc` skill whole: its preflight, every page written again from the requirements in force and the code at `HEAD`, whatever the findings of the pages it replaces (a broken citation on an old page does not stop it), rendered, put in place, and its check.
- Commit only the files the skill writes under `docs/business/` (each `*.archify.md`, the diagram files they name, and their `.html`) in a third commit, the deletions of old pages the skill made included and nothing else deleted (stage them by name, `git add -A -- <those files>`, never the whole directory): `docs(business): write the business document again after ###-feature-name`. It is not left for a review first: the close's pull request is that review. Every other file under `docs/business/` stays as it was.
- Never ask the skill's install question at a close, whether you run in the main session or as the `feature-closer` agent, and never run `install_archify.py`: a close has no yes (spec 040). Where archify is not installed, the preflight's message is the case that held; where node is usable it holds the install command, which the report gives for the person to run later.
- Where the skill writes nothing (archify is not installed, archify fails to render a page, or another case of its preflight, such as no `origin` url that can be written), make no third commit and leave `docs/business/` as it was: the feature still closes with its own commits, and the report says why. The doctor shows S21 `STALE` until the skill is run and its pages committed.
- Still no push and no pull request unless asked.
- Two closes made on parallel branches meet at the merge. Where the files the skill writes conflict when this close's branch is merged with a target into which another close has merged its own third commit, resolve in this order, never by merging two versions of a page by hand: take the target's version of those files, resolve the other conflicts (the living spec keeps both closes' lines; `specs/INDEX.md` is generated again), commit the merge, and only then run the skill on the merge commit and commit what it writes in a commit of its own. The person or session that merges the second close's branch does all of this, before the merge is pushed.

## Survey

A survey reads several features and puts everything that stands in the way of their closes to the user at once. It does step 2 for every feature it was asked about and none of steps 3 to 9. It changes no file and makes no commit.

It needs no clean working tree, no branch outside `release.deploy_branches` and no confirmation that the features are released. Its report names the commit it read and each uncommitted file.

A feature that does not exist, is not `Released`, has an open task, is named by the doctor under S04 to S09, or whose shipped change cannot be found is listed with that reason, and the survey goes on to the next one.

The differences and the unfinished notes of all the features stand in one list whose numbers run on from one feature to the next, so that the user can answer by number:

- A difference: the requirement's id, the words of the spec, what the code does with its file and line, and the text the requirement would have if the code is right.
- A visible rule with no requirement (step 2): where it stands, with its file and line, and the text the requirement would have.
- An unfinished note (step 1): the note's words and the id of what they leave undone.

The report then names each feature with neither an item nor such a reason as one that can be closed.

What follows each answer is done before the feature is closed, by the session that has the user's answers, not by the survey:

- The code is right: the requirement takes the item's text, as convention 1 of `STANDARD.md` says.
- The spec is right: the code is corrected in the Fix lane.
- A visible rule is right: the requirement is added, as convention 1 of `STANDARD.md` says. Where the user gives another rule, that one is added first and the code is corrected to it. Where the user does not want it as a requirement, a line under Decisions says so, with the date.
- A note no longer holds: the Status note is written again, with what was done and when; words kept from before the kit move to `history.md`.
- A note holds: the feature is not closed. Where the work will never be done, the user is asked to change the requirement, as convention 1 says, and the note then leaves nothing undone.

## Report format

For a close; the report of a survey is the one "Survey" describes.

1. Drift items and how each was resolved
2. Living spec: requirements added / changed / removed
3. Comment audit before and after
4. Open questions (contradicting comments, unclear ownership)
5. Proposed rule lines
6. Test and lint output
7. The business document: refreshed, with the skill's report and the third commit's id; or not refreshed, with the case that held (archify not installed, with the install command where node is usable and that the install question was not asked at the close; a render that failed; or the skill's message where it wrote nothing); or no `docs/business/`
