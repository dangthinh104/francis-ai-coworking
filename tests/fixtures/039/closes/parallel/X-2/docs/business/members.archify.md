# Members of the club {#members}

A visitor joins the club by giving a name, the secretary then accepts the new member, and a member may leave the club.

@answer scope="Members of the club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=a8f920f444991e8a68c833a317e8d5a5b219ac2e
@source req-001-fr-001 title="001/FR-001: a visitor joins by giving a name"
@source req-002-fr-001 title="002/FR-001: a name holds at least two letters"
@source req-009-fr-001 title="009/FR-001: a name holds at most forty letters"
@source length title="The longest name" path=src/members.py lines=24:27
@source join title="Joining the club" path=src/members.py lines=11:14
@source req-008-fr-001 title="008/FR-001: a member leaves the club"
@source leave title="Leaving the club" path=src/members.py lines=17:21

## How does a visitor join the club? {#flows}

@workflow id=members-flow title="Joining the club"
| lane visitor | Visitor |
| lane club | Club |
| lane member | Member |
| give | Gives a name | frontend | visitor |
| check | Checks the name | backend | club |
| keep | Adds the member | backend | club |
| leave | Leaves the club | frontend | member |
| give > check | |
| check > keep | two letters or more |
| keep > leave | any time after |

@steps id=flow-joining
| give-name | Gives a name | The visitor gives the name the club will know them by.[](source:req-001-fr-001)[](source:join) | members-flow | give |
| check-name | Checks the name | The club refuses a name of fewer than two letters.[](source:req-002-fr-001)[](source:join) | members-flow | check |
| add-member | Adds the member | The club adds the visitor to its list of members.[](source:req-001-fr-001)[](source:join) | members-flow | keep |

## How does a member leave the club? {#leaving}

@steps id=flow-leaving
| leave-club | Leaves the club | The member leaves the club, and the club marks them as having left.[](source:req-008-fr-001)[](source:leave) | members-flow | leave |

## Which names does the club accept? {#rules}

@list id=rules
| A name holds at least two letters; the club refuses a name of one letter.[](source:req-002-fr-001)[](source:join) |
| A name holds at most forty letters; the club refuses a longer one.[](source:req-009-fr-001)[](source:length) |

## Where does a member stand? {#states}

@diagram lifecycle id=member-states source=members.member.lifecycle.json title="Where a member stands"
