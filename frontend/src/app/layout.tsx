import type { Metadata } from "next";
import "@/app/globals.css";

export const metadata: Metadata = {
  title: "MA-KDS Concept Map Chat",
  description: "A chat-first frontend MVP for interactive learning concept maps.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
