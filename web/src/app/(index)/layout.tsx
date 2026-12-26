import "../globals.css";

export default function IndexLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta httpEquiv="refresh" content="0; url=/en/" />
      </head>
      <body className="font-sans">{children}</body>
    </html>
  );
}
