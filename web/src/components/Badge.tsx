/** Every item says where it came from: official data, a forecast, or curated advice. */
export function Badge({ text, help }: { text: string; help: string }) {
  return (
    <span
      title={help}
      className="inline-block rounded border border-line px-1.5 py-0.5 align-middle text-xs font-semibold tracking-wide text-ink-2"
    >
      [{text}]<span className="sr-only">: {help}</span>
    </span>
  );
}
