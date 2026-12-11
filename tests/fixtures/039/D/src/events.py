"""Events of the club."""


def open_event(title):
    if not title.strip():
        raise ValueError('an event has a title')
    return {'title': title.strip()}
