import "../globals.css";

// Opens the site in the phone's language when it is Sinhala or Tamil, otherwise English.
// Nothing is stored; without JavaScript the meta refresh goes to English.
const PICK_LANGUAGE = `(function(){var l=(navigator.languages||[navigator.language||""]).map(function(x){return String(x).slice(0,2).toLowerCase()}).filter(function(x){return x==="si"||x==="ta"})[0]||"en";location.replace("/"+l+"/")})()`;

export default function IndexLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <script dangerouslySetInnerHTML={{ __html: PICK_LANGUAGE }} />
        <noscript>
          <meta httpEquiv="refresh" content="0; url=/en/" />
        </noscript>
      </head>
      <body className="font-sans">{children}</body>
    </html>
  );
}
