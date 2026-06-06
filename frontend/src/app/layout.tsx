import type { Metadata } from "next";
import "@/app/globals.css";

export const metadata: Metadata = {
  title: "MA-KDS Task Agent",
  description: "A task-first frontend MVP for planning and tracking agent runs.",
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
