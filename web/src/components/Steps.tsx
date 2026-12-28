export function Steps({ items }: { items: string[] }) {
  return (
    <ul className="steps">
      {items.map((item) => <li key={item}>{item}</li>)}
    </ul>
  );
}
