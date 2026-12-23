import { describe, expect, it } from "vitest";

import { asksNewMeeting, newMeetingHref } from "./calendar-links";

describe("calendar links", () => {
  it("asks the panel's own calendar for a new meeting", () => {
    const url = new URL(newMeetingHref("/store/calendar"), "https://gorbusha.tech");
    expect(url.pathname).toBe("/store/calendar");
    expect(asksNewMeeting(url.searchParams)).toBe(true);
  });

  it("opens nothing for a plain calendar or an event's link", () => {
    expect(asksNewMeeting(new URLSearchParams())).toBe(false);
    expect(asksNewMeeting(new URLSearchParams("event=1"))).toBe(false);
  });
});
