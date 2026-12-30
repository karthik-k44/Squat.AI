import React from "react";
import { AlertTriangle } from "lucide-react";
import { PreviewPanel } from "./components/PreviewPanel";
import { ResultsView } from "./components/ResultsView";
import { FailurePanel, ProgressPanel } from "./components/StatusPanels";
import { UploadPanel } from "./components/UploadPanel";
import type { AnalysisJob } from "./hooks/useAnalysisJob";

const CurrentStep: React.FC<{ analysis: AnalysisJob }> = ({ analysis }) => {
  const { job } = analysis;
  if (!job) {
    return (
      <UploadPanel
        uploading={analysis.uploading}
        uploadProgress={analysis.uploadProgress}
        error={analysis.uploadError}
        limits={analysis.limits}
        onFileSelected={analysis.selectFile}
      />
    );
  }
  if (job.status === "uploaded") {
    return (
      <PreviewPanel
        job={job}
        barSeed={analysis.barSeed}
        onBarSeedChange={analysis.setBarSeed}
        onAnalyze={analysis.analyze}
        onReset={analysis.reset}
      />
    );
  }
  if (job.status === "processing") return <ProgressPanel stage={job.stage} progress={job.progress} />;
  if (job.status === "completed" && job.result) {
    return <ResultsView result={job.result} videoUrl={job.video_url} />;
  }
  return <FailurePanel error={job.error} onRetry={analysis.analyze} onReset={analysis.reset} />;
};

export const AnalysisPage: React.FC<{ analysis: AnalysisJob }> = ({ analysis }) => (
  <>
    {!analysis.poseAvailable && (
      <div className="mx-auto mb-6 flex max-w-4xl items-start gap-3 rounded-xl border border-amber-500/40 bg-amber-950/30 p-4 text-xs text-amber-200">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <div>
          <strong>MediaPipe Pose not detected in backend environment.</strong> Install backend
          dependencies (see README.md) before running video analysis.
        </div>
      </div>
    )}
    <CurrentStep analysis={analysis} />
  </>
);
