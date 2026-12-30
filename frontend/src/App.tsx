import { useState } from "react";
import { Header, type Tab } from "./components/Header";
import { AnalysisPage } from "./features/analysis/AnalysisPage";
import { useAnalysisJob } from "./features/analysis/hooks/useAnalysisJob";
import { RulebookPage } from "./features/rulebook/RulebookPage";

export default function App() {
  const [tab, setTab] = useState<Tab>("analyze");
  const analysis = useAnalysisJob();

  const startOver = () => {
    analysis.reset();
    setTab("analyze");
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <Header tab={tab} onTabChange={setTab} onNewVideo={analysis.job ? startOver : undefined} />
      <main className="mx-auto w-full max-w-[1680px] px-4 py-6 sm:px-6 lg:px-8">
        {tab === "skill" ? <RulebookPage /> : <AnalysisPage analysis={analysis} />}
      </main>
    </div>
  );
}
