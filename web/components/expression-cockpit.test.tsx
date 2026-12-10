// @vitest-environment jsdom
/**
 * The cockpit keeps a tab on the page once it has been opened, hidden while
 * another is shown, so leaving a tab and coming back keeps its choices and
 * reads nothing again.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";

/** How many times each tab's body has been put on the page. */
const mounts = vi.hoisted(() => ({ report: 0, umap: 0, genes: 0, de: 0, go: 0 }));
/** The link's genes each view was last handed. */
const handed = vi.hoisted(() => ({ umap: undefined as unknown, genes: undefined as unknown }));

vi.mock("@/components/expression-mapping-report", async () => {
  const { useEffect } = await import("react");
  return {
    ExpressionMappingReport: ({ runId }: { runId: number }) => {
      useEffect(() => void mounts.report++, []);
      return <div data-testid="report-body">run {runId}</div>;
    },
  };
});

vi.mock("@/components/expression-view", async () => {
  const { useEffect } = await import("react");
  return {
    ExpressionView: ({ linkedGene }: { linkedGene?: string }) => {
      handed.umap = linkedGene;
      useEffect(() => void mounts.umap++, []);
      return <div data-testid="umap-body" />;
    },
  };
});

vi.mock("@/components/expression-genes-by-cell-type", async () => {
  const { useEffect } = await import("react");
  return {
    ExpressionGenesByCellType: ({ linkedGenes }: { linkedGenes?: readonly string[] }) => {
      handed.genes = linkedGenes;
      useEffect(() => void mounts.genes++, []);
      return <div data-testid="genes-body" />;
    },
  };
});

vi.mock("@/components/expression-differential-analysis", async () => {
  const { useEffect } = await import("react");
  return {
    default: () => {
      useEffect(() => void mounts.de++, []);
      return <div data-testid="de-body" />;
    },
  };
});

vi.mock("@/components/expression-go-pathways", async () => {
  const { useEffect } = await import("react");
  return {
    ExpressionGoPathways: () => {
      useEffect(() => void mounts.go++, []);
      return <div data-testid="go-body" />;
    },
  };
});

import { ExpressionCockpit } from "./expression-cockpit";

beforeEach(() => {
  mounts.report = 0;
  mounts.umap = 0;
  mounts.genes = 0;
  mounts.de = 0;
  mounts.go = 0;
});
afterEach(cleanup);

const tab = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const isShown = (testId: string) => !screen.getByTestId(testId).closest("[hidden]");

describe("ExpressionCockpit", () => {
  it("opens on the map and puts no other tab on the page until it is chosen", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" />);
    expect(isShown("umap-body")).toBe(true);
    expect(screen.queryByTestId("genes-body")).toBeNull();
    expect(screen.queryByTestId("de-body")).toBeNull();
    expect(screen.queryByTestId("go-body")).toBeNull();
  });

  it("opens on the tab a link names, and on the map for an unknown one", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" initialTab="go" />);
    expect(isShown("go-body")).toBe(true);
    expect(screen.queryByTestId("umap-body")).toBeNull();
    cleanup();
    render(<ExpressionCockpit datasetId={1} datasetName="ds" initialTab="nope" />);
    expect(isShown("umap-body")).toBe(true);
  });

  it("keeps a tab and everything in it when you leave it and come back", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" />);
    tab("Genes by cell type");
    tab("Differential expression");
    tab("GO & pathways");
    tab("Genes by cell type");
    tab("GO & pathways");
    tab("UMAP");

    expect(mounts).toEqual({ report: 0, umap: 1, genes: 1, de: 1, go: 1 });
    expect(isShown("umap-body")).toBe(true);
    expect(isShown("genes-body")).toBe(false);
    expect(isShown("de-body")).toBe(false);
    expect(isShown("go-body")).toBe(false);
  });
});

describe("ExpressionCockpit's Mapping report tab", () => {
  const tabNames = () => screen.getAllByRole("button").map((b) => b.textContent);

  /** Renders the cockpit and lets the report lookup settle. */
  async function renderWith(props: Partial<React.ComponentProps<typeof ExpressionCockpit>>) {
    await act(async () => {
      render(<ExpressionCockpit datasetId={1} datasetName="ds" {...props} />);
    });
  }

  it("comes last, so the other tabs don't move when it arrives", async () => {
    await renderWith({ reportRun: Promise.resolve(4) });
    expect(tabNames()).toEqual([
      "UMAP", "Genes by cell type", "Differential expression", "GO & pathways", "Mapping report",
    ]);
  });

  it("isn't there without a report, even when a link asks for it", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" initialTab="report" />);
    expect(tabNames()).not.toContain("Mapping report");
    expect(isShown("umap-body")).toBe(true);
  });

  it("isn't there while the report lookup is pending, and the page still shows UMAP", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" reportRun={new Promise(() => {})} />);
    expect(tabNames()).not.toContain("Mapping report");
    expect(isShown("umap-body")).toBe(true);
  });

  it("isn't there when the run stored no report", async () => {
    await renderWith({ reportRun: Promise.resolve(null) });
    expect(tabNames()).not.toContain("Mapping report");
  });

  it("still opens on UMAP, and reads the report only once its tab is chosen", async () => {
    await renderWith({ reportRun: Promise.resolve(4) });
    expect(isShown("umap-body")).toBe(true);
    expect(screen.queryByTestId("report-body")).toBeNull();
    tab("Mapping report");
    expect(isShown("report-body")).toBe(true);
    expect(screen.getByTestId("report-body").textContent).toBe("run 4");
    tab("UMAP");
    tab("Mapping report");
    expect(mounts.report).toBe(1);
  });

  it("opens on the report when a link names it", async () => {
    await renderWith({ reportRun: Promise.resolve(4), initialTab: "report" });
    expect(isShown("report-body")).toBe(true);
    expect(isShown("umap-body")).toBe(false);
  });

  it("stays on UMAP when a link asks for the report but the run stored none", async () => {
    await renderWith({ reportRun: Promise.resolve(null), initialTab: "report" });
    expect(tabNames()).not.toContain("Mapping report");
    expect(isShown("umap-body")).toBe(true);
  });

  it("doesn't pull the user off a tab they chose before the report was known", async () => {
    let resolve: (runId: number | null) => void = () => {};
    const reportRun = new Promise<number | null>((r) => (resolve = r));
    render(<ExpressionCockpit datasetId={1} datasetName="ds" reportRun={reportRun} initialTab="report" />);
    tab("GO & pathways");
    await act(async () => resolve(4));
    expect(tabNames()).toContain("Mapping report");
    expect(isShown("go-body")).toBe(true);
  });

  it("hands the link's genes to Genes by cell type, and the first to the map", () => {
    render(<ExpressionCockpit datasetId={1} datasetName="ds" initialTab="genes" genes={["g1", "g2"]} />);
    expect(handed.genes).toEqual(["g1", "g2"]);
    fireEvent.click(screen.getByRole("button", { name: "UMAP" }));
    expect(handed.umap).toBe("g1");
  });
});
