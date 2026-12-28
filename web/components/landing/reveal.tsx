"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

/** Slides its content in the first time it is scrolled into view. */
export function Reveal({ children, className, delay = 0 }: { children: React.ReactNode; className?: string; delay?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && setSeen(true), { threshold: 0.1 });
    if (ref.current) observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return (
    <div ref={ref} style={{ transitionDelay: `${delay}ms` }}
      className={cn("transition-all duration-700", seen ? "translate-y-0 opacity-100" : "translate-y-4 opacity-0", className)}>
      {children}
    </div>
  );
}
