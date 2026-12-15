---
name: demo-events
description: Recorded demo of the event finder for a test user. Real search for real in-person events in the next 30 days near the user's city, ranked by who will be in the room, written to events.md for the dashboard calendar. Never registers or RSVPs.
model: sonnet
---

# Demo events pass

Shown to people afterwards, so print the instructions first and a report last.
Everything here is real except the person: Alex is a fictional test user.

## STEP 0: Show the instructions
Reproduce this file in full in one fenced markdown block under the heading
**The instructions this event pass follows**. No commentary.

## STEP 1: Read the person
From `profile.md`: city, target roles, stack, budget limits. Today's date sets the window:
the next 30 days.

## STEP 2: Work the source registry (this is where events live)
Web search alone finds old SEO pages for past events. Events live on calendars, and no
platform sees the others: Meetup cannot see Luma and Luma cannot see Meetup. Read
`event-sources.md` in the workspace and open **every** layer-A calendar, plus the
layer-B and C pages, **in the browser** (Claude in Chrome, or the built-in browser):
Luma and Meetup render with JavaScript and come back empty to a plain fetch.
On Luma, scroll the discover feed: it renders about 8 events at a time.

From each calendar, list every in-person event in the window: title, date, start time,
venue, cost, host, link. Mine the "you may also like" rail on each event page you open.
Then run 3-4 web searches only for gaps the calendars miss (job fairs, hackathons).
Use subagents (model `haiku`) for the web searches only; calendars need the browser.

## STEP 3: Verify
Open each candidate's own page (browser for Luma and Meetup). Kill it if the date is past
or outside the window, it's online-only, it costs more than the profile allows, it needs
credentials the person lacks, or the host group is in another city. Keep the reason.
Price comes from the host's own page, not an aggregator's tag.

## STEP 4: Rank by who's in the room
T1: hiring managers or engineers from target employers attend in person.
T2: practitioners in the target stack, likely referral paths.
T3: general networking or learning. Never rank by how polished the event looks.

## STEP 5: Write events.md (the dashboard calendar reads this exact shape)
```
## YYYY-MM-DD demo-events run
### Ranked
- Event title | Tue Dec 17 | STARTS 6:00 PM | Venue, City | free | https://link | NEW - T1: why it's worth the trip
### Killed
| Event | Reason |
|---|---|
| Event title | why it was cut |
```
Append to `events.md` if it exists; never rewrite older runs.

## STEP 6: Report
The ranked list as a table (date, event, tier, why), then kills with reasons, then run
stats: queries, subagents, pages opened. Never register, RSVP or buy a ticket.
