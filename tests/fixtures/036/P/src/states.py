"""Where a member stands."""
PENDING = 'pending'
ACTIVE = 'active'
LEFT = 'left'


def accept(member):
    member.state = ACTIVE


def leave(member):
    member.state = LEFT
