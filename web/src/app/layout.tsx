import type { Metadata, Viewport } from "next";
import "./globals.css";

const SITE = "https://perigee-psi.vercel.app";
const TITLE = "Perigee: predicting satellite decay during geomagnetic storms";
const DESC =
  "How well can public data predict LEO orbital decay during geomagnetic storms, and where does the model fail? Backtests on the Feb 2022 Starlink loss and the May 2024 superstorm.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: TITLE,
  description: DESC,
  openGraph: {
    title: TITLE,
    description: DESC,
    url: SITE,
    siteName: "Perigee",
    type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Perigee: altitude of Starlink satellites sagging during the Feb 2022 storm" }],
  },
  twitter: { card: "summary_large_image", title: TITLE, description: DESC, images: ["/og.png"] },
};

export const viewport: Viewport = { themeColor: "#0a0e16", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
