import type { Metadata } from "next";
import { IBM_Plex_Mono, Playfair_Display, Source_Serif_4 } from "next/font/google";
import { ReticleDev } from "./reticle-dev";
import "./globals.css";

const playfair = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair",
  display: "swap",
});

const sourceSerif = Source_Serif_4({
  subsets: ["latin"],
  variable: "--font-serif-body",
  display: "swap",
});

const ibmPlexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Alucard | Franz Kafka",
  description: "Archival correspondence with Franz Kafka, Prague 1924.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${playfair.variable} ${sourceSerif.variable} ${ibmPlexMono.variable}`}
    >
      <body>
        {process.env.NODE_ENV === "development" ? <ReticleDev /> : null}
        {children}
      </body>
    </html>
  );
}
