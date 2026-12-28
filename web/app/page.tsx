import { AttacksSection } from "@/components/landing/attacks-section";
import { BeAgentSection } from "@/components/landing/be-agent-section";
import { ArchitectureSection } from "@/components/landing/architecture-section";
import { ClosingSection } from "@/components/landing/closing-section";
import { HeroSection } from "@/components/landing/hero-section";
import { HowItWorksSection } from "@/components/landing/how-it-works-section";
import { Navigation } from "@/components/landing/navigation";
import { PredictMeSection } from "@/components/landing/predict-me-section";
import { ProblemSection } from "@/components/landing/problem-section";
import { ResultsSection } from "@/components/landing/results-section";

export default function Home() {
  return (
    <div className="noise-overlay relative min-h-screen overflow-x-hidden">
      <Navigation />
      <main>
        <HeroSection />
        <PredictMeSection />
        <BeAgentSection />
        <ProblemSection />
        <HowItWorksSection />
        <ArchitectureSection />
        <AttacksSection />
        <ResultsSection />
      </main>
      <ClosingSection />
    </div>
  );
}
