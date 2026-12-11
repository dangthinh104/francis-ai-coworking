# Events of the club {#events}

The secretary opens an event by giving its title.

@answer scope="Events of the club"
@meta locale=en repo_url=https://example.invalid/club.git repo_revision=73e4f39f689de24f11559ed00bfce176e408f1ed
@source req-006-fr-001 title="006/FR-001: the secretary opens an event by giving its title"
@source open title="Opening an event" path=src/events.py lines=4:7

## How does the secretary open an event? {#flows}

@workflow id=events-flow title="Opening an event"
| lane secretary | Secretary |
| lane club | Club |
| title | Gives a title | frontend | secretary |
| open | Opens the event | backend | club |
| title > open | a title that is not empty |

@steps id=flow-opening
| give-title | Gives a title | The secretary gives the title of the event.[](source:req-006-fr-001)[](source:open) | events-flow | title |
| open-event | Opens the event | The club refuses an event with no title, and opens the others.[](source:req-006-fr-001)[](source:open) | events-flow | open |
