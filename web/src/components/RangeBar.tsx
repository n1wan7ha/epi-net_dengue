import { type District, MEDIAN } from "@/lib/data";
import { type Dictionary, type Locale, formatNumber, formatShortDate } from "@/lib/i18n";

/** The same three marks as in the picture, so each number can be found in it. */
const KEYS = {
  newest: <path d="M8 2l6 6-6 6-6-6z" className="rb-newest" />,
  forecast: <><rect x="0" y="4" width="16" height="8" rx="2" className="rb-range" /><circle cx="8" cy="8" r="4.5" className="rb-point" /></>,
  usual: <path d="M8 0v16" className="rb-usual" />,
};

function Key({ of }: { of: keyof typeof KEYS }) {
  return <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" className="rb-key">{KEYS[of]}</svg>;
}

/** The newest official count, the forecast and a usual week: on one line, and as numbers below it. */
export function RangeBar({ district, week, when, locale, dict }: { district: District; week: District["forecast"][number]; when: string; locale: Locale; dict: Dictionary }) {
  const m = dict.home.mine;
  const n = (value: number) => formatNumber(Math.round(value), locale);
  const newest = district.official.filter((o) => o.cases !== null).at(-1);
  const [low, middle, high] = [week.cases[1], week.cases[MEDIAN], week.cases[5]];
  const top = Math.max(high, week.usual ?? 0, newest?.cases ?? 0, 1) * 1.06;
  const x = (value: number) => 8 + (value / top) * 304;
  return (
    <div className="grid gap-2">
      <h2 className="font-semibold" id="cases-in">{dict.now.casesIn}</h2>
      <svg viewBox="0 0 320 52" className="rb" aria-hidden="true">
        <path d="M8 26H312" className="rb-axis" />
        <path d="M8 20v12" className="rb-axis" />
        <rect x={x(low)} y="16" width={Math.max(x(high) - x(low), 3)} height="20" rx="4" className="rb-range" />
        {week.usual != null && <path d={`M${x(week.usual)} 4v44`} className="rb-usual" />}
        {newest && <path d={`M${x(newest.cases ?? 0)} 17l9 9-9 9-9-9z`} className="rb-newest" />}
        <circle cx={x(middle)} cy="26" r="7" className="rb-point" />
      </svg>
      <dl className="compare" aria-labelledby="cases-in">
        {newest && (
          <div>
            <dt><Key of="newest" />{m.latest}</dt>
            <dd><b>{n(newest.cases ?? 0)}</b> {dict.home.weekOf} {formatShortDate(newest.week_end, locale)}</dd>
          </div>
        )}
        <div>
          <dt><Key of="forecast" />{dict.badges.forecast}: {when}</dt>
          <dd><b>{n(middle)}</b> {m.range}: <span className="whitespace-nowrap">{n(low)}–{n(high)}</span></dd>
        </div>
        {week.usual != null && (
          <div>
            <dt><Key of="usual" />{m.usual}</dt>
            <dd><b>{n(week.usual)}</b> {dict.now.orFewer}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}
