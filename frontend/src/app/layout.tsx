import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { AccessGate } from "@/components/AccessGate";

const inter = localFont({
  src: "../fonts/Inter.ttf",
  weight: "400 800",
  variable: "--font-inter",
  display: "swap",
});

const montserrat = localFont({
  src: "../fonts/Montserrat.ttf",
  weight: "700 900",
  variable: "--font-montserrat",
  display: "swap",
});

const poppins = localFont({
  src: "../fonts/Poppins-Bold.ttf",
  weight: "700",
  variable: "--font-poppins",
  display: "swap",
});

const bebas = localFont({
  src: "../fonts/BebasNeue-Regular.ttf",
  weight: "400",
  variable: "--font-bebas",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Clipper Studio — YouTube to Reels & TikTok",
  description:
    "Ubah link YouTube menjadi video vertikal 9:16 siap upload ke Reels & TikTok lengkap dengan subtitle otomatis.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="id"
      className={`${inter.variable} ${montserrat.variable} ${poppins.variable} ${bebas.variable}`}
    >
      <body className="min-h-screen bg-[#09090b] text-zinc-100 antialiased">
        <AccessGate>{children}</AccessGate>
      </body>
    </html>
  );
}
