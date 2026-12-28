import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";

export function ClosingSection() {
  return (
    <footer className="border-t border-foreground/10">
      <div className="mx-auto max-w-[1400px] px-6 py-24 lg:px-12 lg:py-32">
        <div className="flex flex-col items-start gap-10 border border-foreground p-8 lg:flex-row lg:items-end lg:justify-between lg:p-16">
          <h2 className="max-w-3xl font-display text-4xl leading-tight tracking-tight lg:text-6xl">Ask the agents why 7B can’t add fractions.</h2>
          <Button asChild size="lg" className="group h-14 rounded-full px-8 text-base">
            <a href="/console/#tour">Take the two-minute tour <ArrowRight className="transition-transform group-hover:translate-x-1" aria-hidden="true" /></a>
          </Button>
        </div>
        <p className="mt-10 text-sm text-muted-foreground">Foretell. Every class, student and answer here is made up.</p>
      </div>
    </footer>
  );
}
