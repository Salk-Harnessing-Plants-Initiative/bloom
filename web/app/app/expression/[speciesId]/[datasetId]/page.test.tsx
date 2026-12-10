// @vitest-environment jsdom
/** The dataset page tells "no such dataset" apart from "the database failed". */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen } from "@testing-library/react";

/** What the dataset lookup answers in each test. */
const lookup = vi.hoisted(() => ({
  result: { data: null as unknown, error: null as { message: string } | null },
}));

vi.mock("@/lib/supabase/server", () => ({
  createServerSupabaseClient: async () => ({
    from: () => ({
      select: () => ({
        // Only maybeSingle: `.single()` turns "no such dataset" into an error.
        eq: () => ({ maybeSingle: async () => lookup.result }),
      }),
    }),
  }),
  getUser: async () => null,
}));
vi.mock("mixpanel", () => ({ default: { init: vi.fn() } }));
vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));
/** The props the cockpit was last given. */
const cockpit = vi.hoisted(() => ({ props: null as Record<string, unknown> | null }));
vi.mock("@/components/expression-cockpit", () => ({
  ExpressionCockpit: (props: Record<string, unknown>) => {
    cockpit.props = props;
    return <div data-testid="cockpit" />;
  },
}));
vi.mock("@/components/expression-dataset-banner", () => ({ default: () => null }));
vi.mock("@/components/scientist-badge", () => ({ default: () => null }));
// The reports each run stored, and the files read.
const reports = vi.hoisted(() => ({
  stored: new Map<number, Map<string, string>>(),
  asked: [] as number[],
  hang: false,
  fail: false,
}));
vi.mock("@/lib/rnaseq-reports", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/rnaseq-reports")>()),
  storedReports: async (_c: unknown, runId: number) => {
    reports.asked.push(runId);
    if (reports.hang) await new Promise(() => {});
    if (reports.fail) throw new Error("fetch failed");
    return new Set(reports.stored.get(runId)?.keys() ?? []);
  },
  readReport: async (_c: unknown, runId: number, file: string) => {
    const text = reports.stored.get(runId)?.get(file);
    if (text === undefined) return { missing: true };
    return text === "UNREADABLE" ? { error: "gateway timeout" } : { text };
  },
}));

import Dataset from "./page";

async function renderPage(searchParams?: { tab?: string; gene?: string | string[] }) {
  const page = await Dataset({
    params: Promise.resolve({ datasetId: "1", speciesId: "2" }),
    searchParams: searchParams && Promise.resolve(searchParams),
  });
  // Lets the run's reports, read without holding the page up, arrive.
  await act(async () => {
    render(page);
  });
}

beforeEach(() => {
  lookup.result = { data: null, error: null };
  reports.hang = false;
  reports.fail = false;
});
afterEach(cleanup);

describe("the dataset page", () => {
  it("says the dataset could not be loaded when the database fails, not that it does not exist", async () => {
    lookup.result = { data: null, error: { message: "connection refused" } };
    await renderPage();
    expect(screen.getByText("Could not load this dataset: connection refused")).toBeTruthy();
    expect(screen.queryByText("Dataset not found.")).toBeNull();
  });

  it("says a dataset that does not exist was not found", async () => {
    await renderPage();
    expect(screen.getByText("Dataset not found.")).toBeTruthy();
  });

  it("shows the cockpit for a dataset that exists", async () => {
    lookup.result = {
      data: { id: 1, name: "MYB41", kind: "full", species: { common_name: "thale cress" }, people: null },
      error: null,
    };
    await renderPage();
    expect(screen.getByTestId("cockpit")).toBeTruthy();
  });

  it("opens the cockpit on the tab and genes the link names", async () => {
    lookup.result = {
      data: { id: 1, name: "MYB41", kind: "full", species: { common_name: "thale cress" }, people: null },
      error: null,
    };
    await renderPage({ tab: "genes", gene: ["AT4G28110,AT1G01010", "AT4G28110"] });
    expect(cockpit.props?.initialTab).toBe("genes");
    expect(cockpit.props?.genes).toEqual(["AT4G28110", "AT1G01010"]);
  });

  it("opens the cockpit on no genes without a gene in the link", async () => {
    lookup.result = {
      data: { id: 1, name: "MYB41", kind: "full", species: { common_name: "thale cress" }, people: null },
      error: null,
    };
    await renderPage();
    expect(cockpit.props?.genes).toEqual([]);
  });

  describe("the Cell Ranger QC section", () => {
    const fromRun = (metadata: object | null) => ({
      data: { id: 1, name: "TEST SRA sc_71 root", kind: "full", metadata, people: null, species: { common_name: "Arabidopsis" } },
      error: null,
    });
    const CSV = 'Estimated Number of Cells,Median Genes per Cell,Number of Reads\n"5,066","1,642","137,437,089"\n';

    it("shows the key metrics and the report of the run that made the dataset", async () => {
      reports.stored = new Map([[8, new Map([["web_summary.html", "<html/>"], ["metrics_summary.csv", CSV]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      const section = screen.getByRole("region", { name: "Quality control · Cell Ranger" });
      expect(section.textContent).toContain("Estimated Number of Cells5,066");
      expect(section.textContent).toContain("Median Genes per Cell1,642");
      expect(section.textContent).not.toContain("Number of Reads");
      const links = Array.from(section.querySelectorAll("a")).map((a) => [a.textContent, a.getAttribute("href")]);
      expect(links).toEqual([
        ["Open the full report", "/app/rnaseq-runs/8/report"],
        ["Run 8", "/app/rnaseq-runs/8"],
      ]);
      // Cell Ranger's cell count isn't the dataset's: it says so.
      expect(section.textContent).toContain("As Cell Ranger counted them, before Bloom's analysis kept only cells");
    });

    it("shows the metrics without a report link when the run stored only its metrics", async () => {
      reports.stored = new Map([[8, new Map([["metrics_summary.csv", CSV]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      const section = screen.getByRole("region", { name: "Quality control · Cell Ranger" });
      expect(section.textContent).toContain("Estimated Number of Cells5,066");
      expect(Array.from(section.querySelectorAll("a")).map((a) => a.textContent)).toEqual(["Run 8"]);
    });

    it("links the report alone, with no metrics or caption, when the metrics can't be read", async () => {
      reports.stored = new Map([[8, new Map([["web_summary.html", "<html/>"], ["metrics_summary.csv", "UNREADABLE"]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      const section = screen.getByRole("region", { name: "Quality control · Cell Ranger" });
      expect(section.querySelector("dl")).toBeNull();
      expect(section.textContent).not.toContain("As Cell Ranger counted them");
      expect(Array.from(section.querySelectorAll("a")).map((a) => a.textContent)).toEqual(["Open the full report", "Run 8"]);
    });

    it("shows nothing when the run's folder holds neither report", async () => {
      reports.stored = new Map([[8, new Map([["notes.txt", "x"]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      expect(screen.queryByRole("region", { name: "Quality control · Cell Ranger" })).toBeNull();
    });

    it("shows nothing for a dataset no run made, without asking for reports", async () => {
      reports.asked = [];
      lookup.result = fromRun({});
      await renderPage();
      expect(screen.queryByRole("region", { name: "Quality control · Cell Ranger" })).toBeNull();
      expect(reports.asked).toEqual([]);
    });

    it("shows the page, the cockpit and a QC placeholder while storage has not answered", async () => {
      reports.hang = true;
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      expect(screen.getByTestId("cockpit")).toBeTruthy();
      const placeholder = screen.getByRole("region", { name: "Quality control · Cell Ranger" });
      expect(placeholder.textContent).toContain("Reading the run's reports…");
    });

    it("shows no QC placeholder for a dataset no run made", async () => {
      reports.hang = true;
      lookup.result = fromRun({});
      await renderPage();
      expect(screen.queryByText("Reading the run's reports…")).toBeNull();
    });

    it("keeps the page and drops only the QC section when reading the reports throws", async () => {
      reports.fail = true;
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      expect(screen.getByTestId("cockpit")).toBeTruthy();
      expect(screen.queryByRole("region", { name: "Quality control · Cell Ranger" })).toBeNull();
      await expect(cockpit.props?.reportRun).resolves.toBeNull();
    });

    it("tells the cockpit the run's report once it is known", async () => {
      reports.stored = new Map([[8, new Map([["web_summary.html", "<html/>"]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      await expect(cockpit.props?.reportRun).resolves.toBe(8);
    });

    it("tells the cockpit there is no report when the run stored only metrics", async () => {
      reports.stored = new Map([[8, new Map([["metrics_summary.csv", CSV]])]]);
      lookup.result = fromRun({ rnaseq_run_id: 8 });
      await renderPage();
      await expect(cockpit.props?.reportRun).resolves.toBeNull();
    });

    it("shows nothing when the run stored no reports", async () => {
      reports.stored = new Map();
      lookup.result = fromRun({ rnaseq_run_id: 9 });
      await renderPage();
      expect(screen.queryByRole("region", { name: "Quality control · Cell Ranger" })).toBeNull();
    });
  });
});
