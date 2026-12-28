import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AnimatedSphere } from "./animated-sphere";
import { PredictionSheet } from "./prediction-sheet";

export function HeroSection() {
  return (
    <section className="relative flex min-h-[92svh] flex-col justify-center overflow-hidden">
      <div aria-hidden="true" className="pointer-events-none absolute -right-40 top-1/2 h-[600px] w-[600px] -translate-y-1/2 opacity-15 lg:right-0 lg:opacity-40 lg:h-[800px] lg:w-[800px]">
        <AnimatedSphere />
      </div>
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 opacity-30"
        style={{ backgroundImage: "linear-gradient(to right, var(--border) 1px, transparent 1px), linear-gradient(to bottom, var(--border) 1px, transparent 1px)", backgroundSize: "8.33% 12.5%" }} />
      <div className="relative z-10 mx-auto grid w-full max-w-[1400px] grid-cols-[minmax(0,1fr)] items-center gap-14 px-6 pb-16 pt-32 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)] lg:gap-16 lg:px-12">
        <div>
          <h1 className="appear font-display text-[clamp(3.25rem,7.4vw,7.25rem)] leading-[0.92] tracking-tight">
            Don’t explain it. <span className="relative inline-block">Predict it.<span aria-hidden="true" className="absolute -bottom-1 left-0 right-0 h-3 bg-tick/20" /></span>
          </h1>
          <p className="appear mt-10 max-w-xl text-xl leading-relaxed text-muted-foreground lg:text-2xl" style={{ animationDelay: "150ms" }}>
            A classroom memory that AI agents share. Nothing goes in until it correctly predicts what a student will do next.
          </p>
          <div className="appear mt-10 flex flex-col items-start gap-4 sm:flex-row" style={{ animationDelay: "250ms" }}>
            <Button asChild size="lg" className="group h-14 rounded-full px-8 text-base">
              <a href="/console/">Open the teacher’s desk <ArrowRight className="transition-transform group-hover:translate-x-1" aria-hidden="true" /></a>
            </Button>
            <Button asChild size="lg" variant="outline" className="h-14 rounded-full border-foreground/20 px-8 text-base hover:bg-foreground/5">
              <a href="#predict-me">Can it predict you?</a>
            </Button>
          </div>
        </div>
        <div className="appear pb-3 pr-3" style={{ animationDelay: "350ms" }}><PredictionSheet /></div>
      </div>
    </section>
  );
}
