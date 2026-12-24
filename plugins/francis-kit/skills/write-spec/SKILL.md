---
name: write-spec
description: Turn a request into a feature spec in the francis-kit shape - choose the lane, read what exists, ask once, write spec.md, lint it, and stop at Draft. Use when asked to specify, write or draft a spec, to turn a requirement or a ticket into a feature, when a spec is too big and has to be split, or to review a spec before a person approves it.
---

# Write a spec

A spec says what the system will do, in sentences a test can prove. It is written before the plan and it stops at `Draft`: only a person sets `Approved`.

The shape is the standard's (`${CLAUDE_SKILL_DIR}/../../STANDARD.md`). Where the project has Spec Kit commands (it has `.specify/scripts/` or `.specify/templates/`), they create the directory and the file; otherwise create them by hand. This skill decides what goes in the file.

## Before writing

1. **May an agent write specs here?** Read `CLAUDE.md` and the constitution. Where they say specs are written by people, stop and say so; offer to review a spec a person wrote instead.
2. **Which lane?** (`STANDARD.md`, "Three lanes".) Say it in one line with the reason.
   - Behaviour does not change: **Fix**. No spec. Stop here and use the Fix lane of `flow`. Unsure between Fix and Spec: it is Spec.
   - One capability, about 3 to 12 requirements: **Spec**. Continue.
   - More than that: **Split**. Write one page of intent with the user (the problem, what is in, what is out), cut it into at most five features that can each ship alone, and write them one at a time, the first one first.
3. **Read what exists.** `specs/_living/<capability>/spec.md` for what the system does today, `specs/INDEX.md` for features in the same capability, the map for where it lives (when a project has no map yet, say so and go on). A requirement that already exists is modified under its own id (`005/FR-002`), not written again. One that already holds and does not change is named in Why or in a user story and listed nowhere else.

## Ask once

Put every question in one message, each with the answer you would guess, so the user can reply "yes" to most of them. Ask only what changes a requirement:

- Who does it, and what they have in hand when they start.
- What must be true when it is done, in their words.
- What happens on the unhappy paths that matter here: no permission, bad input, the thing is already done, two people at once.
- What is out of scope. Write that down too.
- Numbers: limits, amounts, times, rounding. Never invent one.
- The visible rules ("Rules for a requirement"): the order of each list, what decides a tie in it, what a list or a total leaves out, each default, limit and rounding.

What the user cannot answer yet stays in the spec as `[NEEDS CLARIFICATION: the question]`, inside the requirement it blocks or under "Open questions", nowhere else. A spec holding one cannot be approved.

## Write

`specs/NNN-slug/spec.md`, the next free number, in the project's language for prose:

```
# Feature Specification: <title>

**Status**: Draft
**Ticket**: <id, or none while a Draft>
**Capability**: <the one capability this changes; a new one is named here and gets its directory under specs/_living/ when the feature is closed>

## Why
<the problem, for whom, in three or four sentences>

## User stories
<each one independently testable, most valuable first>

## Requirements
- **FR-001**: The system MUST <one behaviour a test can prove>.

## Success criteria
- **SC-001**: <a number or an observation, not an adjective>

## Out of scope
- <what a reader might expect and will not get>

## Open questions
- [NEEDS CLARIFICATION: <a question that belongs to no single requirement>]

## Decisions
<how each open question was answered and by whom, written when it is answered; `- none` while there is nothing to record>

## Added
<ids that are new, one per line: `- FR-001`; write `- none` when a section is empty>

## Modified
<`005/FR-002` and its new text, for each requirement of an earlier feature this one changes>

## Removed
<ids that no longer hold; a requirement listed here is no longer declared>
```

Rules for a requirement:

- One behaviour per id. "and" between two behaviours is two requirements.
- MUST, SHOULD or MAY, and a subject: who or what does it.
- It says what, never how: no table, class, endpoint or library, unless the user's requirement is that interface.
- A test could fail it. "Fast", "friendly", "secure" are not requirements; a time, a message, a refusal are. A success criterion is an observation unless the user gave the number.
- A visible rule is a requirement, not a line of the plan. It is one of six, where a person who uses the product meets it: the order of a list, what decides a tie in it, what a list or a total leaves out, a default, a limit, a rounding. Nothing else is one: not a label, a colour, a wait or a retry.
- Permission and money are stated, never implied: who may, who may not, which amount, which rounding.
- A risky rule carries worked examples, in each spec that adds or changes it. A risky rule is a requirement about money, about permission, about a state that cannot be undone, or about a limit that refuses a person something or costs money; another limit, such as the number of rows on a page, is not one. A worked example is one case of it with concrete values: what is given, and what comes out. It carries two at the boundary (the last value before the outcome changes, and the first value after it) and one refusal (a case the rule turns down), each where the rule has it; one more past the boundary where the outcome grows with the value; one ordinary case where it has neither; more only when the owner asks.
- A worked example is one case in a plain sentence, on an indented line of its own under its requirement with no blank line between, what is given first and the result last. S20 (the spec history) and the commit guard read a requirement's text in this form only: in a table, in a section of its own or after a blank line, an approved amount changes and nothing reports it.
- The values of an example come from the requirement's text or from the owner, never from what the code gives. A value neither has given is asked like any other number.

Worked examples, with invented values; the first rule has a boundary and no refusal, the second a refusal and no boundary:

```
- **FR-003**: The system MUST charge 5,000 for each day late after day 2.
  - Example, at the boundary: 2 days late, fee 0.
  - Example, at the boundary: 3 days late, fee 5,000.
  - Example, past the boundary: 4 days late, fee 10,000.
- **FR-004**: The system MUST let only a librarian waive a late fee.
  - Example, refused: a member waives their own fee of 5,000, the waiver is refused and the fee stays 5,000.
```

## Check

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/spec_lint.py" --root <project root> NNN
python3 "${CLAUDE_SKILL_DIR}/../kit-init/scripts/spec_index.py" --root <project root>
```

`NNN` is the feature's number or its directory name. Exit 0 is clean, 1 an error, 2 nothing could be read. Paste the output. An error is fixed. A warning is fixed or answered in one line to the user (more than 12 requirements: propose the split). On a Draft or Approved spec the lint also warns, by id, about a requirement that holds two behaviours: a second MUST, SHOULD, MAY, PHẢI, KHÔNG ĐƯỢC or NÊN in capitals (the PHẢI of KHÔNG PHẢI, "is not", does not count), or `and also`, `as well as`, `và cũng`. Split it into two ids; words quoted in backticks do not count. On an Approved spec, put the split to the owner before making it: splitting the requirement changes what was approved. The gate of a project runs this lint without `--strict`: an error fails the pull request, a warning does not.

Then hand the spec to the `spec-reviewer` agent, which reads it without this conversation. Its findings are resolved or put to the user before anyone is asked to approve.

## Stop

Report: the lane, the questions still open, the lint output, the reviewer's findings. The status stays `Draft`. Do not write `plan.md`, do not start code.

Commit the Draft in a commit of its own, and do not amend or squash it into the commit of the approval before the push, so the history shows the Draft before the approval. Where you may not commit, rule 13 of `flow` applies.

When the lint is clean, no question is open and the Draft is committed, ask for the approval in one question of its own, for example: "Approve 007-late-fees, 6 requirements, no open question?" The question also shows each risky rule you marked with all its worked examples, word for word, or says that there is none: the owner confirms the marks and the values with the approval. Only a yes to that question lets you write `**Status**: Approved`, with a line under Decisions that says who approved and on which date. Anything else leaves it at `Draft`.

## Reviewing a spec someone else wrote

Run the lint, then answer with file and line:

1. Which requirement can no test fail?
2. Which two statements contradict each other: a requirement against another, against the living spec, against "Out of scope" or against what `## Modified` declares?
3. Which unhappy path has no requirement: no permission, bad input, done twice, two at once?
4. Which number is missing or was invented, and which visible rule has no requirement? Which risky rule has no worked example, and which example does not follow from the text of its requirement?
5. What is in the spec that the stated problem does not need?
6. Is the lane right: would an open question, once answered, make this two capabilities or more than 12 requirements?

Report findings. Do not rewrite the spec: its author decides.
