# Members of the club {#members}

A visitor joins the club by giving a name, and the secretary then accepts the new member.

@answer scope="Members of the club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=62d71b94b58783cab717b2eb4e27a5b6bfdff92d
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

@steps id=flow-more-2
| more-2-step | Step 2 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-3
| more-3-step | Step 3 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-4
| more-4-step | Step 4 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-5
| more-5-step | Step 5 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-6
| more-6-step | Step 6 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-7
| more-7-step | Step 7 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

@steps id=flow-more-8
| more-8-step | Step 8 of another flow | The club does this as a visitor joins.[](source:req-001-fr-001)[](source:join) |

## Which names does the club accept? {#rules}

@list id=rules
| A name holds at least two letters; the club refuses a name of one letter.[](source:req-002-fr-001)[](source:join) |
| Rule number 2 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 3 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 4 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 5 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 6 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 7 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 8 holds for every name.[](source:req-002-fr-001)[](source:join) |
| Rule number 9 holds for every name.[](source:req-002-fr-001)[](source:join) |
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

## Where does a member stand? {#states}

@diagram lifecycle id=member-states source=members.member.lifecycle.json title="Where a member stands"

@diagram lifecycle id=member-states-2 source=members.view2.lifecycle.json title="Where a member stands, view 2"

@diagram lifecycle id=member-states-3 source=members.view3.lifecycle.json title="Where a member stands, view 3"
