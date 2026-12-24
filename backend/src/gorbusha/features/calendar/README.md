# calendar

The account's own calendar: events, categories, repeating series and reminders, with an event linked to the order, supplier, store, person, task, note or call it is about.

- Plan: [docs/gorbusha/14-G8-RETAINED.md](../../../../../docs/gorbusha/14-G8-RETAINED.md) (G8.5).
- Public surface: `contracts.py` — the events `calendar.event.created`, `.changed` and `.cancelled`.
- Provides `ACCOUNT_DATA_HANDLERS`: the attendee rows a person appears in, for export and erasure; and `meetings.pending_events`: the rooms whose event is still to come.

## Tables

`calendars`, `calendar_categories`, `calendar_events`, `calendar_recurrences`, `calendar_reminders`, `calendar_reminder_deliveries`, `calendar_attendees`, `calendar_external_links`.

## Rules

- A series is one row and a recurrence rule; `domain/recurrence.py` computes which occurrences fall in a window, so a list never reads more than its window.
- A link to a platform object is a type and an id, checked under the viewer's access when it is saved and when it is read.
- A video room made for an event stays open until the event, or the last turn of its series, is an hour past (`application/pending_rooms.py`, the `meetings.pending_events` port); an event moved ahead after its room closed gets a new room and link when it is saved. Saving an event gives its room the event's title (`RoomLinks.rename`), so a renamed event is a renamed meeting; a room not made for an event keeps its own title.
- The reminder sweep runs every minute and writes one delivery per person and occurrence; the cabinet acknowledges it.

## Routes

`/v1/calendar/events`, `/v1/calendar/categories`, `/v1/calendar/links` (choices for the form) and `/v1/calendar/reminders`.

## Leo

`calendar.events` reads; `calendar.create`, `calendar.update` and `calendar.delete` change an event after the person approves the card.

`calendar.update` carries only what changes: the card freezes the sent fields and `CalendarEvents.amend` lays them over the event as it is stored when the card runs (`channels/agent_event_drafts.py`), so a rename keeps the video link, the reminders and the recurrence. An absent or null field stays; `clear` names what to remove. A new time of a repeating event names the turn the person means (`occurrence_starts_at`), and the series moves by as much.
