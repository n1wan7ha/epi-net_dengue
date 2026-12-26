// NFR5 audit: every Track B screen carries the demo watermark and asks not to be indexed.
// Run after `npm run build`: node scripts/check-watermark.mjs
import { existsSync, readFileSync } from "node:fs";

const SCREENS = ["", "report", "track", "my-reports", "dashboard", "phi", "admin", "map"];
const NEEDED = {
  banner: 'data-watermark="banner"',
  overlay: 'data-watermark="overlay"',
  notice: "DEMO – NOT FOR OPERATIONAL USE",
  noindex: '<meta name="robots" content="noindex, nofollow"/>',
};

let failed = 0;
for (const screen of SCREENS) {
  const file = `out/${screen ? `${screen}/` : ""}index.html`;
  if (!existsSync(file)) {
    console.error(`MISSING ${file}`);
    failed++;
    continue;
  }
  const html = readFileSync(file, "utf8");
  const missing = Object.entries(NEEDED).filter(([, text]) => !html.includes(text)).map(([name]) => name);
  console.log(`${missing.length ? "FAIL" : "ok  "} /demo/${screen}${missing.length ? `: no ${missing.join(", ")}` : ""}`);
  failed += missing.length ? 1 : 0;
}
console.log(`${SCREENS.length - failed}/${SCREENS.length} screens watermarked and noindex`);
process.exit(failed ? 1 : 0);
