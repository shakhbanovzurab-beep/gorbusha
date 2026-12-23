/** Адрес календаря, который сразу открывает форму новой видеовстречи. */
export const newMeetingHref = (calendarHref: string) => `${calendarHref}?new=meeting`;

/** Просит ли адрес календаря открыть форму новой видеовстречи. */
export const asksNewMeeting = (params: URLSearchParams) => params.get("new") === "meeting";
