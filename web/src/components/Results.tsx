import results from "@/data/results.json";
import { type Dictionary, type Locale, formatNumber } from "@/lib/i18n";

/** Test scores of every model (tools/results.py). The table is the chart: each error has its bar. */
export function Results({ locale, text }: { locale: Locale; text: Dictionary["method"] }) {
  const rows = results.models.map((r, i) => ({ ...r, name: text.models[i] })).sort((a, b) => a.mae - b.mae);
  const ours = results.models[0];
  const longest = Math.max(...rows.map((r) => r.mae));
  return (
    <section>
      <h2 className="mb-1 text-lg font-semibold">{text.resultsTitle}</h2>
      <p>{text.results.replace("{mae}", ours.mae.toFixed(1)).replace("{million}", formatNumber(Math.round(ours.mae * 10), locale))}</p>
      <table className="results">
        <thead>
          <tr>{text.columns.map((name) => <th key={name} scope="col">{name}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.model} data-ours={r.model === ours.model ? "" : undefined}>
              <th scope="row">{r.name}</th>
              <td>
                <span>{r.mae.toFixed(2)}</span>
                <i aria-hidden="true" style={{ width: `${(r.mae / longest) * 100}%` }} />
              </td>
              <td>{r.wis.toFixed(2)}</td>
              <td>{r.cover80}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>{text.resultsNote}</p>
      <p className="soft mt-2">{text.noChart}</p>
    </section>
  );
}
