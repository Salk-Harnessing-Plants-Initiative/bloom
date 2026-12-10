"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { ExpressionView } from "@/components/expression-view";
import DifferentialExpressionAnalysis from "@/components/expression-differential-analysis";
import { ExpressionGenesByCellType } from "@/components/expression-genes-by-cell-type";
import { ExpressionGoPathways } from "@/components/expression-go-pathways";
import { ExpressionMappingReport } from "@/components/expression-mapping-report";
// The remaining tabs stay disabled until their schema is plumbed through —
// re-enable one by uncommenting its import, its entry in the Tab union, its
// button and its body.
// import ExpressionCorrelation from "@/components/expression-correlation-page";
// import ExpressonDownloadFiles from "@/components/expression-download-files";
import { ExpressionThemeProvider } from "@/components/expression-theme-provider";
import type { DeFocus } from "@/components/expression-lib/de-types";

type Tab = "report" | "umap" | "genes" | "de" | "go"; // | "correlation" | "download";
const TABS: readonly Tab[] = ["umap", "genes", "de", "go", "report"];
const NO_GENES: readonly string[] = [];

export interface ExpressionCockpitProps {
  datasetId: number;
  datasetName: string;
  /** The tab to open on, e.g. "go" from a link; an unknown one opens UMAP. */
  initialTab?: string;
  /** The run whose Cell Ranger report the Mapping report tab shows, once known; no tab without one. */
  reportRun?: Promise<number | null>;
  /** Genes named in the link (`?gene=`): Genes by cell type opens on them, UMAP on the first. */
  genes?: readonly string[];
}

/** The tabs around a dataset: UMAP, genes by cell type, differential expression, GO & pathways,
 * and its mapping report (when its run stored one). */
export function ExpressionCockpit({
  datasetId,
  datasetName,
  initialTab,
  reportRun,
  genes = NO_GENES,
}: ExpressionCockpitProps) {
  const [reportRunId, setReportRunId] = useState<number | null>(null);
  const available = TABS.filter((t) => t !== "report" || reportRunId !== null);
  const first = available.find((t) => t === initialTab) ?? "umap";
  const [tab, setTab] = useState<Tab>(first);
  // A tab stays on the page once opened, hidden while another shows, so it keeps its choices and data.
  const [opened, setOpened] = useState<ReadonlySet<Tab>>(() => new Set<Tab>([first]));
  const chosen = useRef(false);
  const open = (next: Tab) => {
    chosen.current = true;
    setTab(next);
    setOpened((prev) => (prev.has(next) ? prev : new Set(prev).add(next)));
  };
  // The report tab arrives after the page: storage is read without holding the page up.
  useEffect(() => {
    if (!reportRun) return;
    let current = true;
    reportRun.then(
      (runId) => {
        if (!current) return;
        setReportRunId(runId);
        if (runId !== null && initialTab === "report" && !chosen.current) {
          setTab("report");
          setOpened((prev) => new Set(prev).add("report"));
        }
      },
      () => {},
    );
    return () => {
      current = false;
    };
  }, [reportRun, initialTab]);
  // The comparison the UMAP tab last asked the DE tab to show.
  const [deFocus, setDeFocus] = useState<DeFocus | null>(null);
  const showDe = (target: DeFocus) => {
    setDeFocus({ clusterId: target.clusterId, contrast: target.contrast });
    open("de");
  };

  return (
    <ExpressionThemeProvider>
    <div className="bg-white border border-stone-200 rounded-lg overflow-hidden">
      {/* Tab strip */}
      <div className="border-b border-stone-200 bg-white px-5 flex items-center gap-1 overflow-x-auto">
        <TabBtn active={tab === "umap"} onClick={() => open("umap")}>
          UMAP
        </TabBtn>
        <TabBtn active={tab === "genes"} onClick={() => open("genes")}>
          Genes by cell type
        </TabBtn>
        <TabBtn active={tab === "de"} onClick={() => open("de")}>
          Differential expression
        </TabBtn>
        <TabBtn active={tab === "go"} onClick={() => open("go")}>
          GO &amp; pathways
        </TabBtn>
        {/* Last: it can arrive after the page, and must not move the other tabs. */}
        {reportRunId !== null && (
          <TabBtn active={tab === "report"} onClick={() => open("report")}>
            Mapping report
          </TabBtn>
        )}
        {/*
        <TabBtn
          active={tab === "correlation"}
          onClick={() => setTab("correlation")}
        >
          Correlation
        </TabBtn>
        <TabBtn active={tab === "download"} onClick={() => setTab("download")}>
          Download
        </TabBtn>
        */}
      </div>

      {/* Tab body */}
      <div className="p-5 bg-stone-50 min-h-[640px]">
        {reportRunId !== null && opened.has("report") && (
          <div hidden={tab !== "report"}>
            <ExpressionMappingReport runId={reportRunId} />
          </div>
        )}
        {opened.has("umap") && (
          <div hidden={tab !== "umap"}>
            <ExpressionView
              datasetId={datasetId}
              datasetName={datasetName}
              onShowDe={showDe}
              linkedGene={genes[0]}
            />
          </div>
        )}
        {opened.has("genes") && (
          <div hidden={tab !== "genes"}>
            <ExpressionGenesByCellType datasetId={datasetId} linkedGenes={genes} />
          </div>
        )}
        {opened.has("de") && (
          <div hidden={tab !== "de"}>
            <DifferentialExpressionAnalysis file_id={datasetId} focus={deFocus} />
          </div>
        )}
        {opened.has("go") && (
          <div hidden={tab !== "go"}>
            <ExpressionGoPathways datasetId={datasetId} />
          </div>
        )}
        {/*
        {tab === "correlation" && <ExpressionCorrelation file_id={datasetId} />}
        {tab === "download" && (
          <ExpressonDownloadFiles
            file_id={datasetId}
            file_name={datasetName}
          />
        )}
        */}
      </div>
    </div>
    </ExpressionThemeProvider>
  );
}

function TabBtn({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={
        "relative py-3 px-4 text-sm font-medium whitespace-nowrap transition-colors " +
        (active ? "text-stone-900" : "text-stone-500 hover:text-stone-800")
      }
    >
      {children}
      {active && (
        <span className="absolute left-3 right-3 bottom-0 h-0.5 bg-lime-700 rounded-full" />
      )}
    </button>
  );
}

export default ExpressionCockpit;
