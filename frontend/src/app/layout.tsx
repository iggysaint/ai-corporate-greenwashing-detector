import type { Metadata, Viewport } from "next";
import { Literata, Schibsted_Grotesk } from "next/font/google";
import { Footer, Header } from "@/components/header";
import { WorkspaceProvider } from "@/components/workspace";
import "./globals.css";

const sans = Schibsted_Grotesk({ variable: "--font-schibsted", subsets: ["latin", "latin-ext"] });
const doc = Literata({ variable: "--font-literata", subsets: ["latin", "latin-ext"] });

export const metadata: Metadata = {
  title: { default: "Substantia: are ESG claims backed up?", template: "%s | Substantia" },
  description:
    "Read a company's sustainability claims beside the evidence in its own published report. For US SEC filings and Ghana Stock Exchange companies.",
};

export const viewport: Viewport = { themeColor: "#063c49" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${doc.variable} antialiased`}>
      <body>
        <WorkspaceProvider>
          <Header />
          <main id="main" className="mx-auto max-w-[1240px] px-4 sm:px-8">
            {children}
          </main>
          <Footer />
        </WorkspaceProvider>
      </body>
    </html>
  );
}
