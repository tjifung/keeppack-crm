import type { Metadata } from "next";
import "@fontsource/playfair-display/400.css";
import "./globals.css";
import Header from "@/components/Header";
import SessionProvider from "@/providers/SessionProvider";
import PostHogProvider from "@/providers/PostHogProvider";
import PostHogPageView from "@/components/PostHogPageView";
import Footer from "@/components/Footer";
import { SettingsProvider } from "@/providers/SettingsProvider";
import { KeyboardShortcutsProvider } from "@/providers/KeyboardShortcutsContext";
import CommandPalette from "@/components/CommandPalette";
import MobileBottomNav from "@/components/MobileBottomNav";
import { Suspense } from "react";

export const metadata: Metadata = {
  title: "Keeppack — Sheety Uji Coba",
  description: "A tactile, paper-inspired CRM built on Google Sheets",
  icons: {
    icon: "/icon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        className={`antialiased font-sans`}
      >
        <PostHogProvider>
          <Suspense fallback={null}>
            <PostHogPageView />
          </Suspense>
          <SessionProvider>
            <SettingsProvider>
              <KeyboardShortcutsProvider>
                <div className="min-h-screen flex flex-col bg-paper text-ink">
                  <Header />
                  <main className="flex-1 relative"><div role="status" className="px-4 py-2 text-center text-sm border-b">KEEPPACK · UJI COBA SHEETY — belum menggantikan CRM aktif</div>{children}</main>
                  <Footer />
                  {/* Spacer for mobile bottom nav */}
                  <div className="h-20 md:hidden" />
                  <CommandPalette />
                  <MobileBottomNav />
                </div>
              </KeyboardShortcutsProvider>
            </SettingsProvider>
          </SessionProvider>
        </PostHogProvider>
      </body>
    </html>
  );
}
