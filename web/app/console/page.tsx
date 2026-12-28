import type { Metadata } from "next";
import { Console } from "@/components/console/shell";

export const metadata: Metadata = { title: "Teacher’s desk, Foretell" };

export default function ConsolePage() {
  return <Console />;
}
