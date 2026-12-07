import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "Vedhansh Schools | School workspace",
  description: "The Vedhansh Educational Institutions school workspace.",
};

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
