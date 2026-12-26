// The demo notice on every screen (NFR5). There is no close button on purpose. The
// diagonal text ignores the mouse (pointer-events-none), so it never blocks a button.
export const NOTICE = "DEMO – NOT FOR OPERATIONAL USE";

export function Watermark() {
  return (
    <>
      <div
        role="note"
        data-watermark="banner"
        className="sticky top-0 z-50 bg-red-700 px-4 py-2 text-center text-sm font-bold text-white"
      >
        {NOTICE} · MOCK DATA · Every person, place and report here is made up.
      </div>
      <div
        aria-hidden="true"
        data-watermark="overlay"
        className="pointer-events-none fixed inset-0 z-40 flex flex-wrap content-around justify-around overflow-hidden select-none"
      >
        {Array.from({ length: 12 }, (_, i) => (
          <span key={i} className="-rotate-30 text-3xl font-black whitespace-nowrap text-red-700/10">
            {NOTICE}
          </span>
        ))}
      </div>
    </>
  );
}