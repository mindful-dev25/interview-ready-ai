import type { Metadata } from "next";
import AccountProvider from "@/components/Account";
import "./globals.css";

export const metadata: Metadata = {
  title: "Interview Ready AI",
  description: "Claude-backed interview preparation with agentic RAG and human review.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AccountProvider>{children}</AccountProvider>
      </body>
    </html>
  );
}
