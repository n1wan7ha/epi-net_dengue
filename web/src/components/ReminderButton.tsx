"use client";

import { weeklyReminder } from "@/lib/calendar";
import type { Dictionary } from "@/lib/i18n";

/** Makes the calendar file in the browser: nothing is sent and no account is needed. */
export function ReminderButton({ dict }: { dict: Dictionary }) {
  const t = dict.clean;
  function save() {
    const file = new Blob([weeklyReminder(t.remindTitle, t.list.join("\n"))], { type: "text/calendar;charset=utf-8" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = "epi-net-clean-up.ics";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  }
  return (
    <div className="grid justify-items-start gap-2">
      <button type="button" className="btn btn-main" onClick={save}>{t.remind}</button>
      <p className="soft">{t.remindHelp}</p>
    </div>
  );
}
