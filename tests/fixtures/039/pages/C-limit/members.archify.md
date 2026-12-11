# Members and the club's records {#members}

A visitor joins the club by giving a name; the secretary keeps the club's Alphas, Betas, Gammas and Deltas and moves each from one state to the next.

@answer scope="Members and records of the club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=bafe5ab5110cfa5c839ee747e2fad5808686ed28
@source req-001-fr-001 title="001/FR-001: a visitor joins by giving a name"
@source req-001-fr-002 title="001/FR-002: an Alpha is open or closed"
@source req-001-fr-004 title="001/FR-004: a Beta is draft or sent"
@source req-001-fr-005 title="001/FR-005: a Gamma is new or done"
@source req-001-fr-006 title="001/FR-006: a Delta is idle or busy"
@source req-001-fr-007 title="001/FR-007: closing an Alpha"
@source req-001-fr-008 title="001/FR-008: sending a Beta"
@source req-001-fr-009 title="001/FR-009: finishing a Gamma"
@source req-001-fr-010 title="001/FR-010: starting a Delta"
@source req-001-fr-011 title="001/FR-011: reopening an Alpha"
@source req-002-fr-001 title="002/FR-001: a name holds at least two letters"
@source join title="Joining the club" path=src/members.py lines=11:14
@source alpha title="The states of an Alpha" path=src/objects.py lines=2:2
@source beta title="The states of a Beta" path=src/objects.py lines=3:3
@source gamma title="The states of a Gamma" path=src/objects.py lines=4:4
@source delta title="The states of a Delta" path=src/objects.py lines=5:5

## How does a visitor join the club? {#flows}

@workflow id=members-flow title="Joining the club"
| lane visitor | Visitor |
| lane club | Club |
| give | Gives a name | frontend | visitor |
| check | Checks the name | backend | club |
| keep | Adds the member | backend | club |
| give > check | |
| check > keep | two letters or more |

@steps id=flow-joining
| give-name | Gives a name | The visitor gives the name the club will know them by.[](source:req-001-fr-001)[](source:join) | members-flow | give |
| check-name | Checks the name | The club refuses a name of fewer than two letters.[](source:req-002-fr-001)[](source:join) | members-flow | check |
| add-member | Adds the member | The club adds the visitor to its list of members.[](source:req-001-fr-001)[](source:join) | members-flow | keep |

## What does the club allow? {#rules}

@list id=rules
| A name holds at least two letters; the club refuses a name of one letter.[](source:req-002-fr-001)[](source:join) |
| An Alpha is open or closed.[](source:req-001-fr-002)[](source:alpha) |
| A Beta is a draft or sent.[](source:req-001-fr-004)[](source:beta) |
| A Gamma is new or done.[](source:req-001-fr-005)[](source:gamma) |
| A Delta is idle or busy.[](source:req-001-fr-006)[](source:delta) |
| The secretary closes an open Alpha.[](source:req-001-fr-007) |
| The secretary sends a draft Beta.[](source:req-001-fr-008) |
| The secretary finishes a new Gamma.[](source:req-001-fr-009) |
| The secretary reopens a closed Alpha.[](source:req-001-fr-011) |
| Rule number 10 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 11 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 12 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 13 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 14 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 15 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 16 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 17 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 18 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 19 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 20 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 21 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 22 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 23 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 24 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 25 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 26 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 27 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 28 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 29 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 30 holds for every name.[](source:req-002-fr-001)[](source:join) |

## Where does an Alpha stand? {#alpha}

@diagram lifecycle id=alpha-states source=members.alpha.lifecycle.json title="Where an Alpha stands"

## Where does a Beta stand? {#beta}

@diagram lifecycle id=beta-states source=members.beta.lifecycle.json title="Where a Beta stands"

## Where does a Gamma stand? {#gamma}

@diagram lifecycle id=gamma-states source=members.gamma.lifecycle.json title="Where a Gamma stands"

## How does a Delta move? {#moves}

Only three of the four kinds of record that have states are drawn above: those that the most requirements name, and among those named as often, the one named first.

@comparison id=moves label="Record" columns="From,To,When"
| Delta | Idle | Busy | The secretary starts an idle Delta.[](source:req-001-fr-010) |
