# Members of the club {#members}

A visitor joins the club by giving a name, and the secretary then accepts the new member.

@answer scope="Members of the club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=73e4f39f689de24f11559ed00bfce176e408f1ed
@source req-001-fr-001 title="001/FR-001: a visitor joins by giving a name"
@source req-002-fr-001 title="002/FR-001: a name holds at least two letters"
@source join title="Joining the club" path=src/members.py lines=11:14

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

## Which names does the club accept? {#rules}

@list id=rules
| A name holds at least two letters; the club refuses a name of one letter.[](source:req-002-fr-001)[](source:join) |

## Where does a member stand? {#states}

@diagram lifecycle id=member-states source=members.member.lifecycle.json title="Where a member stands"
