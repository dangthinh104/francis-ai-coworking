# The club {#club}

A small club keeps the list of its members: a visitor joins by giving a name, and the secretary accepts each new member, greets it and sees where every member stands.

- Visitors, who join the club.
- The secretary, who accepts and greets each new member and follows every member.

@answer scope="The whole club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=89fcfe97b14fdf16a0e70db103bef91dd849a6b6

## Who does what? {#who}

@diagram workflow id=who-does-what title="Who does what" spec="{\"schema_version\": 2, \"diagram_type\": \"workflow\", \"meta\": {\"title\": \"Who does what\", \"output\": \"who-does-what.html\", \"locale\": \"en\"}, \"lanes\": [{\"id\": \"visitor\", \"label\": \"Visitor\"}, {\"id\": \"secretary\", \"label\": \"Secretary\"}], \"nodes\": [{\"id\": \"join\", \"lane\": \"visitor\", \"col\": 0, \"type\": \"frontend\", \"label\": \"Joins the club\", \"href\": \"members.html\"}, {\"id\": \"accept\", \"lane\": \"secretary\", \"col\": 1, \"type\": \"backend\", \"label\": \"Accepts a new member\", \"href\": \"members.html\"}, {\"id\": \"follow\", \"lane\": \"secretary\", \"col\": 3, \"type\": \"backend\", \"label\": \"Sees where a member stands\", \"href\": \"members.html\"}, {\"id\": \"greet\", \"lane\": \"secretary\", \"col\": 2, \"type\": \"backend\", \"label\": \"Greets a new member\", \"href\": \"members.html\"}], \"edges\": [{\"from\": \"join\", \"to\": \"accept\"}, {\"from\": \"accept\", \"to\": \"greet\"}, {\"from\": \"greet\", \"to\": \"follow\"}]}"

## Where can you read more? {#pages}

The page on members tells how a visitor joins and is greeted, which names the club accepts and where a member stands. Point at a step of the diagram to open it.
