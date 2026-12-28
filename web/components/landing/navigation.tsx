"use client";

import { useEffect, useState } from "react";
import { Menu, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const LINKS = [
  { name: "Try it", href: "#predict-me" },
  { name: "The problem", href: "#problem" },
  { name: "How it works", href: "#how-it-works" },
  { name: "Architecture", href: "#architecture" },
  { name: "Attacks", href: "#attacks" },
  { name: "Results", href: "#results" },
];

export function Navigation() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 20);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={cn("fixed z-50 transition-all duration-500", scrolled ? "inset-x-4 top-4" : "inset-x-0 top-0")}>
      <nav aria-label="Main" className={cn("mx-auto border transition-all duration-500", scrolled || open
        ? "max-w-[1200px] rounded-2xl border-foreground/10 bg-background/90 shadow-lg backdrop-blur-xl"
        : "max-w-[1400px] border-transparent")}>
        <div className={cn("flex items-center justify-between px-6 transition-all duration-500 lg:px-8", scrolled ? "h-14" : "h-20")}>
          <a href="/" className={cn("font-display tracking-tight transition-all duration-500", scrolled ? "text-xl" : "text-2xl")}>Foretell</a>
          <div className="hidden items-center gap-12 md:flex">
            {LINKS.map((link) => (
              <a key={link.name} href={link.href} className="group relative text-sm text-foreground/70 transition-colors hover:text-foreground">
                {link.name}
                <span className="absolute -bottom-1 left-0 h-px w-0 bg-foreground transition-all duration-300 group-hover:w-full" />
              </a>
            ))}
          </div>
          <Button asChild size="sm" className="hidden rounded-full px-5 md:inline-flex"><a href="/console/">Open the desk</a></Button>
          <button type="button" className="p-2 md:hidden" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls="menu" aria-label={open ? "Close menu" : "Open menu"}>
            {open ? <X className="size-6" /> : <Menu className="size-6" />}
          </button>
        </div>
        {open && (
          <div id="menu" className="appear flex flex-col gap-5 px-6 pb-8 pt-4 md:hidden">
            {LINKS.map((link) => <a key={link.name} href={link.href} onClick={() => setOpen(false)} className="font-display text-4xl">{link.name}</a>)}
            <Button asChild className="mt-2 h-12 rounded-full"><a href="/console/">Open the desk</a></Button>
          </div>
        )}
      </nav>
    </header>
  );
}
