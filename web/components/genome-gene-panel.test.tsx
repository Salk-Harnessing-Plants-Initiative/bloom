// @vitest-environment jsdom
/** The gene strip above the genome browser: what it shows for a selected gene, and the dataset choice. */

import { afterEach, describe, expect, it, onTestFinished, vi } from "vitest";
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
  datasetPageReads: () => ({}),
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

  it("keeps its frame, saying so, for a feature that is not one of the build's genes or a failed lookup", async () => {
    setUp();
    readBrowserGene.mockResolvedValue(null);
    show();
    expect(await screen.findByText("AT1G01010 is not one of Bloom's genes in athaliana.col-0.hpiv02 v1.")).toBeTruthy();

    cleanup();
    readBrowserGene.mockRejectedValue(new Error("The gene could not be looked up."));
    show();
    const failed = await screen.findByText("The gene could not be looked up.");
    expect(failed.className).toMatch(/min-h-\[9rem\]/);
    expect(failed.className).toMatch(/text-red-700/);
  });

  it("says it is busy from the click until every shown dataset is read, then that it is done", async () => {
    setUp();
    const late = Promise.withResolvers<unknown>();
    datasetExpression.mockReturnValue(late.promise);
    const onBusyChange = vi.fn();
    show({ onBusyChange });
    expect(onBusyChange).toHaveBeenLastCalledWith(true);
    await screen.findByText("Reading expression…");
    expect(onBusyChange).toHaveBeenLastCalledWith(true);
    late.resolve(ROWS);
    await screen.findByText("25.0%");
    expect(onBusyChange).toHaveBeenLastCalledWith(false);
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

  it("lists clusters in numeric order, cells in no cluster last, each value under its own cluster", async () => {
    setUp();
    // Each cluster has its own numbers, given out of order, so a row out of step with the header shows.
    const row = (cluster_id: string | null, ordinal: number | null, cells: number, share: number, mean: number) => ({
      ordinal,
      cluster_id,
      name: cluster_id,
      cells,
      expressing: Math.round(cells * share),
      share,
      mean,
    });
    datasetExpression.mockResolvedValue({
      ...ROWS,
      rows: [
        row("c10", 2, 30, 0.3, 0.03),
        row(null, null, 4, 0, 0),
        row("c0", 0, 10, 0.1, 0.01),
        row("c2", 3, 20, 0.2, 0.02),
        row("c1", 1, 11, 0.11, 0.011),
      ],
    });
    show();
    await screen.findByText("c10");
    const [corner, ...clusters] = screen.getAllByRole("columnheader").map((c) => c.textContent);
    expect(corner).toBe("Cluster");
    expect(clusters).toEqual(["c0", "c1", "c2", "c10", "No cluster"]);
    const values = (label: RegExp) =>
      Array.from(screen.getByRole("rowheader", { name: label }).parentElement!.querySelectorAll("td")).map((td) => td.textContent);
    expect(values(/^Cells$/)).toEqual(["10", "11", "20", "30", "4"]);
    expect(values(/^% expressing$/)).toEqual(["10.0%", "11.0%", "20.0%", "30.0%", "0.0%"]);
    expect(values(/^Mean/)).toEqual(["0.010", "0.011", "0.020", "0.030", "0.000"]);
    expect(screen.getByText("4 clusters")).toBeTruthy(); // cells in no cluster are not a cluster
    // The label column stays put with an edge drawn as a shadow, which scrolls with it (a border may not).
    for (const label of [screen.getByRole("columnheader", { name: "Cluster" }), screen.getByRole("rowheader", { name: "Cells" })]) {
      expect(label.className).toMatch(/sticky left-0/);
      expect(label.className).toMatch(/shadow-\[1px_0_0_/);
    }
    expect(screen.getByRole("heading", { level: 2 }).parentElement!.className).toMatch(/sticky top-0/);
  });

  it("gives a dataset without the gene one line with its name, and no table", async () => {
    setUp();
    datasetExpression.mockResolvedValue({ status: "no counts", message: "AT1G01010 is not among this dataset's genes." });
    show();
    const note = await screen.findByText("AT1G01010 is not among this dataset's genes.");
    expect(note.parentElement!.querySelector("h3")?.textContent).toBe("Dataset 16");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("link", { name: "UMAP" })).toBeNull();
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

  it("brings a dataset just added into view once its table is read", async () => {
    setUp();
    const scrollIntoView = vi.fn();
    const before = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = scrollIntoView;
    onTestFinished(() => {
      Element.prototype.scrollIntoView = before;
    });
    const props = { selected: SELECTED, bloomBuilds: BUILDS, onDatasetsChange: vi.fn() };
    const { rerender } = render(<GenomeGenePanel datasetIds={[16]} {...props} />);
    await screen.findByLabelText("Single-cell dataset");
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(props.onDatasetsChange).toHaveBeenLastCalledWith([16, 15]);
    rerender(<GenomeGenePanel datasetIds={[16, 15]} {...props} />);
    await screen.findByRole("heading", { name: "Dataset 15" });
    await vi.waitFor(() => expect(scrollIntoView).toHaveBeenCalledTimes(1));
    expect(scrollIntoView.mock.contexts[0]).toBe(screen.getByRole("heading", { name: "Dataset 15" }).closest("div.rounded"));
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

  it("stops showing a dataset through its ×, only while more than one is shown", async () => {
    setUp();
    const onDatasetsChange = show({ datasetIds: [16, 15] });
    await screen.findByRole("heading", { name: "Dataset 15" });
    fireEvent.click(screen.getByRole("button", { name: "Stop showing Dataset 15" }));
    expect(onDatasetsChange).toHaveBeenLastCalledWith([16]);

    cleanup();
    show({ datasetIds: [16] });
    await screen.findByRole("heading", { name: "Dataset 16" });
    expect(screen.queryByRole("button", { name: /Stop showing/ })).toBeNull();
  });

  it("says while it reads, and when the gene, the datasets or a dataset's expression cannot be read", async () => {
    setUp();
    readBrowserGene.mockReturnValue(new Promise(() => {}));
    show();
    expect(screen.getByText("Looking up AT1G01010…")).toBeTruthy();

    cleanup();
    setUp();
    readBrowserGene.mockRejectedValue(new Error("The gene could not be looked up."));
    show();
    expect(await screen.findByText("The gene could not be looked up.")).toBeTruthy();

    cleanup();
    setUp();
    readVersionDatasets.mockRejectedValue(new Error("The genome version's datasets could not be read."));
    show();
    expect(await screen.findByText("The genome version's datasets could not be read.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Orthologs" })).toBeTruthy();

    cleanup();
    setUp();
    datasetExpression.mockReturnValue(new Promise(() => {}));
    show();
    expect(await screen.findByText("Reading expression…")).toBeTruthy();

    cleanup();
    setUp();
    datasetExpression.mockRejectedValue(new Error("boom"));
    show();
    expect(await screen.findByText("boom")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "UMAP" })).toBeNull();
  });

  it("never shows an earlier gene's answers under a newer gene", async () => {
    setUp();
    const late = Promise.withResolvers<unknown>();
    readBrowserGene.mockImplementation(async (_client: unknown, _build: number, id: string) => ({ id, name: null, nameIsUnique: false }));
    datasetExpression.mockImplementation((_d: BrowserDataset, _v: number, gene: { id: string }) =>
      gene.id === "AT1G01010"
        ? late.promise
        : Promise.resolve({ ...ROWS, geneName: gene.id, rows: [{ ...ROWS.rows[0], name: "Endodermis" }] }),
    );
    const props = { bloomBuilds: BUILDS, datasetIds: [], onDatasetsChange: vi.fn() };
    const { rerender } = render(<GenomeGenePanel selected={SELECTED} {...props} />);
    await screen.findByText("Reading expression…");

    rerender(<GenomeGenePanel selected={{ assembly: ASSEMBLY, gene: "AT2G01010" }} {...props} />);
    expect(await screen.findByText("0 · Endodermis")).toBeTruthy();
    late.resolve(ROWS); // the first gene's answer arrives after the second gene's
    await vi.waitFor(() => expect(datasetExpression).toHaveBeenCalledTimes(2));
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByText("0 · Cortex")).toBeNull();
    expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("AT2G01010 · athaliana.col-0.hpiv02 v1");
    expect(screen.getByRole("link", { name: "UMAP" }).getAttribute("href")).toBe("/app/expression/2/16?gene=AT2G01010");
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
