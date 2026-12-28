import { sriLankaToday } from "./data";

const escape = (text: string) => text.replace(/([\\;,])/g, "\\$1").replace(/\n/g, "\\n");

/** A calendar file with a clean-up reminder every Sunday at 9:00 in Sri Lanka. */
export function weeklyReminder(title: string, notes: string, today = sriLankaToday()): string {
  const day = new Date(`${today}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + ((7 - day.getUTCDay()) % 7 || 7));
  const date = day.toISOString().slice(0, 10).replace(/-/g, "");
  return [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//EPI-NET//Weekly clean-up//EN",
    "BEGIN:VEVENT",
    "UID:weekly-clean-up@epi-net-dengue.vercel.app",
    `DTSTAMP:${date}T000000Z`,
    // 9:00 to 9:10 in Sri Lanka is 3:30 to 3:40 UTC all year: there is no summer time.
    `DTSTART:${date}T033000Z`,
    `DTEND:${date}T034000Z`,
    "RRULE:FREQ=WEEKLY",
    `SUMMARY:${escape(title)}`,
    `DESCRIPTION:${escape(notes)}`,
    "BEGIN:VALARM",
    "ACTION:DISPLAY",
    `DESCRIPTION:${escape(title)}`,
    "TRIGGER:PT0M",
    "END:VALARM",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ].join("\r\n");
}
