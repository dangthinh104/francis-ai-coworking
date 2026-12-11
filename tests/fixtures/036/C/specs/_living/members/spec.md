# Living spec: members

What the club's members can do today. A visitor joins the club by giving a name; the secretary keeps the club's Alphas, Betas, Gammas and Deltas. Each requirement keeps the id it was first given and ends with the feature it came from.

## Requirements

- **001/FR-001**: A visitor MUST be able to join the club by giving a name. (specs/001-a)
- **001/FR-002**: An Alpha MUST stand in one of two states, open or closed. (specs/001-a)
- **001/FR-003**: Removed by specs/008-z (was specs/001-a)
- **001/FR-004**: A Beta MUST stand in one of two states, draft or sent. (specs/001-a)
- **001/FR-005**: A Gamma MUST stand in one of two states, new or done. (specs/001-a)
- **001/FR-006**: A Delta MUST stand in one of two states, idle or busy. (specs/001-a)
- **001/FR-007**: An Alpha MUST move from open to closed when the secretary closes it. (specs/001-a)
- **001/FR-008**: A Beta MUST move from draft to sent when the secretary sends it. (specs/001-a)
- **001/FR-009**: A Gamma MUST move from new to done when the secretary finishes it. (specs/001-a)
- **001/FR-010**: A Delta MUST move from idle to busy when the secretary starts it. (specs/001-a)
- **001/FR-011**: A closed Alpha MUST move back to open when the secretary reopens it. (specs/001-a)
