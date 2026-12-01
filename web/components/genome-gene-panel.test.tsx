// @vitest-environment jsdom
/** The panel under the genome browser: what it shows for a selected gene, and the dataset choice. */

import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";

import { GenomeGenePanel } from "@/components/genome-gene-panel";
import type { BrowserDataset } from "@/lib/jbrowse/browser-datasets";

const readBrowserGene = vi.hoisted(() => vi.fn());
const readVersionDatasets = vi.hoisted(() => vi.fn());
const readCandidate = vi.hoisted(() => vi.fn());
const datasetExpression = vi.hoisted(() => vi.fn());

vi.mock("@/lib/supabase/client", () => ({ createClientSupabaseClient: () => ({}) }));
vi.mock("@/lib/jbrowse/gene-expression", () => ({
  readBrowserGene,
  datasetExpression,
  supabaseExpressionReads: () => ({}),
}));
vi.mock("@/lib/jbrowse/gene-candidate", async (actual) => ({
  ...(await actual<typeof import("@/lib/jbrowse/gene-candidate")>()),
  readCandidate,
}));
vi.mock("@/lib/jbrowse/browser-datasets", async (actual) => ({
  ...(await actual<typeof import("@/lib/jbrowse/browser-datasets")>()),
  readVersionDatasets,
}));

const ASSEMBLY = "athaliana.col-0.hpiv02.v1";
const BUILDS = { [ASSEMBLY]: 7 };
const SELECTED = { assembly: ASSEMBLY, gene: "AT1G01010" };
const ds = (id: number): BrowserDataset => ({
  id,
  name: `Dataset ${id}`,
  speciesId: 2,
  versionId: 9,
  cells: 1200,
  units: "log1p",
});
const ROWS = {
  status: "rows",
  geneName: "AT1G01010",
  rows: [
    { ordinal: 0, cluster_id: "0", name: "Cortex", cells: 800, expressing: 200, share: 0.25, mean: 0.5 },
    { ordinal: null, cluster_id: null, name: null, cells: 4, expressing: 0, share: 0, mean: 0 },
  ],
};

function setUp({ datasets = [ds(16), ds(15)], candidate = null as unknown } = {}) {
  readBrowserGene.mockResolvedValue({ id: "AT1G01010", name: "NAC001", nameIsUnique: true });
  readVersionDatasets.mockResolvedValue({ versionId: 9, datasets });
  readCandidate.mockImplementation(async () => {
    if (candidate instanceof Error) throw candidate;
    return candidate;
  });
  datasetExpression.mockResolvedValue(ROWS);
}

const show = (props: Partial<Parameters<typeof GenomeGenePanel>[0]> = {}) => {
  const onDatasetsChange = vi.fn();
  render(
    <GenomeGenePanel selected={SELECTED} bloomBuilds={BUILDS} datasetIds={[]} onDatasetsChange={onDatasetsChange} {...props} />,
  );
  return onDatasetsChange;
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("GenomeGenePanel", () => {
  it("asks for a click until a Bloom gene is selected", () => {
    show({ selected: null });
    expect(screen.getByText(/Click a gene in a Bloom genome/)).toBeTruthy();
  });

  it("shows nothing for a feature that is not one of the build's genes", async () => {
    setUp();
    readBrowserGene.mockResolvedValue(null);
    const { container } = render(
      <GenomeGenePanel selected={SELECTED} bloomBuilds={BUILDS} datasetIds={[]} onDatasetsChange={vi.fn()} />,
    );
    await vi.waitFor(() => expect(readBrowserGene).toHaveBeenCalled());
    await vi.waitFor(() => expect(container.textContent).toBe(""));
  });

  it("shows the newest dataset's table per cluster, with its UMAP link, orthologs and candidate status", async () => {
    setUp();
    show();
    expect(await screen.findByText("0 · Cortex")).toBeTruthy();
    expect(screen.getByText("No cluster")).toBeTruthy();
    expect(screen.getByText("25.0%")).toBeTruthy();
    expect(screen.getByText("Mean (all cells, log1p)")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Dataset 16" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "Dataset 15" })).toBeNull();
    expect(screen.getByRole("link", { name: "UMAP" }).getAttribute("href")).toBe("/app/expression/2/16?gene=AT1G01010");
    expect(screen.getByRole("link", { name: "Orthologs" }).getAttribute("href")).toBe("/app/orthofinder?search=AT1G01010");
    expect(screen.getByText("Not an HPI gene candidate.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Genes page" })).toBeNull();
  });

  it("shows a candidate's status, linked to the Genes page", async () => {
    setUp({ candidate: { gene: "AT1G01010.TAIR10", status: "Validated", category: "Root depth" } });
    show();
    expect(await screen.findByText(/HPI gene candidate: Validated · Root depth/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Genes page" }).getAttribute("href")).toBe("/app/genes?gene=AT1G01010.TAIR10");
  });

  it("still shows orthologs and expression when candidates cannot be read", async () => {
    setUp({ candidate: new Error("The candidate status could not be read.") });
    show();
    expect(await screen.findByText("The candidate status could not be read.")).toBeTruthy();
    expect(await screen.findByText("0 · Cortex")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Orthologs" })).toBeTruthy();
  });

  it("shows one dataset's error without hiding the others", async () => {
    setUp();
    datasetExpression.mockImplementation(async (dataset: BrowserDataset) =>
      dataset.id === 15 ? { status: "error", message: "Its count file is not valid JSON." } : ROWS,
    );
    show({ datasetIds: [16, 15] });
    expect(await screen.findByText("Its count file is not valid JSON.")).toBeTruthy();
    expect(await screen.findByText("0 · Cortex")).toBeTruthy();
  });

  it("switches and adds datasets through the picker, and refuses a fifth", async () => {
    setUp({ datasets: [ds(16), ds(15), ds(12), ds(11), ds(10)] });
    const onDatasetsChange = show();
    await screen.findByLabelText("Single-cell dataset");
    fireEvent.change(screen.getByLabelText("Single-cell dataset"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Show instead" }));
    expect(onDatasetsChange).toHaveBeenLastCalledWith([12]);
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(onDatasetsChange).toHaveBeenLastCalledWith([16, 12]);

    cleanup();
    const full = show({ datasetIds: [16, 15, 12, 11] });
    await screen.findByLabelText("Single-cell dataset");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(full).not.toHaveBeenCalled();
    expect(screen.getByText("At most 4 datasets can be shown at once.")).toBeTruthy();
  });

  it("says when a named dataset is not on the version, and when the version has none", async () => {
    setUp();
    show({ datasetIds: [40] });
    expect(await screen.findByText(/Dataset 40 is not on this genome version/)).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Dataset 16" })).toBeTruthy();

    cleanup();
    setUp({ datasets: [] });
    show();
    expect(await screen.findByText("No single-cell dataset records this genome version.")).toBeTruthy();
  });
});
