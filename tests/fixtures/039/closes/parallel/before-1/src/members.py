"""Members of the club."""
from states import LEFT, PENDING


class Member:
    def __init__(self, name):
        self.name = name
        self.state = PENDING


def join(name):
    if len(name.strip()) < 2:
        raise ValueError('a name holds at least two letters')
    return Member(name.strip())


def leave(member):
    if member.state == LEFT:
        raise ValueError('the member has already left')
    member.state = LEFT
    return member


def check_length(name):
    if len(name.strip()) > 40:
        raise ValueError('a name holds at most forty letters')
    return name
