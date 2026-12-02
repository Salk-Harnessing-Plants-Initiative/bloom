import { describe, expect, it, vi } from "vitest";

import { NoStoredExpressionError } from "@/components/expression-lib/gene-counts";

import { called as has, fakeSupabase } from "./__fixtures__/fake-supabase";
import type { BrowserDataset } from "./browser-datasets";
import {
  datasetExpression,
  datasetPageReads,
  readBrowserGene,
  type BrowserGene,
  type ExpressionReads,
} from "./gene-expression";

const client = vi.hoisted(() => ({
  searchGenes: vi.fn(),
  fetchCells: vi.fn(),
  fetchClusters: vi.fn(),
  fetchGeneCounts: vi.fn(),
}));
vi.mock("@/components/expression-lib/scrna-client", () => client);

const DATASET: BrowserDataset = { id: 15, name: "Roots", speciesId: 1, versionId: 9, cells: 4, units: "log1p" };
const GENE: BrowserGene = { id: "AT1G01010", name: "NAC001", nameIsUnique: true };
const CLUSTERS = [
  { ordinal: 0, cluster_id: "0", name: "Cortex" },
  { ordinal: 1, cluster_id: "1", name: null },
];

/** A dataset holding `held`, spelled as the dataset spells them. */
const holding = (...held: string[]) =>
  vi.fn(async (_id: number, name: string) => held.find((h) => h.toLowerCase() === name.toLowerCase()) ?? null);

function reads(over: Partial<ExpressionReads> = {}): ExpressionReads {
  return {
    datasetGene: holding("AT1G01010"),
    counts: vi.fn(async () => Float32Array.from([2, 0, 1, 0])),
    cells: vi.fn(async () => ({ ordinals: [0, 0, 1, 1], clusters: CLUSTERS })),
    ...over,
  };
}

describe("datasetExpression", () => {
  it("gives each cluster's cells, % expressing and mean over all cells", async () => {
    const r = reads();
    expect(await datasetExpression(DATASET, 9, GENE, r)).toEqual({
      status: "rows",
      geneName: "AT1G01010",
      rows: [
        { ordinal: 0, cluster_id: "0", name: "Cortex", cells: 2, expressing: 1, share: 0.5, mean: 1 },
        { ordinal: 1, cluster_id: "1", name: null, cells: 2, expressing: 1, share: 0.5, mean: 0.5 },
      ],
    });
    expect(r.counts).toHaveBeenCalledWith(15, "AT1G01010", 4);
  });

  it("does not read a dataset on another genome version, or on none", async () => {
    for (const dataset of [DATASET, { ...DATASET, versionId: null }]) {
      const r = reads();
      expect(await datasetExpression(dataset, 10, GENE, r)).toEqual({
        status: "other version",
        message: "This dataset is on another genome version.",
      });
      expect(r.datasetGene).not.toHaveBeenCalled();
    }
  });

  it("matches the gene by ID first", async () => {
    const r = reads({ datasetGene: holding("NAC001", "AT1G01010") });
    const got = await datasetExpression(DATASET, 9, GENE, r);
    expect(got.status === "rows" && got.geneName).toBe("AT1G01010");
    expect(r.counts).toHaveBeenCalledWith(15, "AT1G01010", 4);
    expect(r.datasetGene).toHaveBeenCalledTimes(1);
  });

  it("matches the ID ignoring case, reading the gene as the dataset spells it", async () => {
    const r = reads({ datasetGene: holding("At1g01010") });
    const got = await datasetExpression(DATASET, 9, GENE, r);
    expect(got.status === "rows" && got.geneName).toBe("At1g01010");
    expect(r.counts).toHaveBeenCalledWith(15, "At1g01010", 4);
  });

  it("matches by name when the dataset has no gene with the ID and only one browser gene has the name", async () => {
    const r = reads({ datasetGene: holding("NAC001") });
    const got = await datasetExpression(DATASET, 9, GENE, r);
    expect(got.status === "rows" && got.geneName).toBe("NAC001");
    expect(r.counts).toHaveBeenCalledWith(15, "NAC001", 4);
  });

  it("never guesses: a name several browser genes share is not matched", async () => {
    const r = reads({ datasetGene: holding("NAC001") });
    expect(await datasetExpression(DATASET, 9, { ...GENE, nameIsUnique: false }, r)).toEqual({
      status: "no counts",
      message: "AT1G01010 is not among this dataset's genes.",
    });
    expect(r.datasetGene).toHaveBeenCalledTimes(1);
    expect(r.counts).not.toHaveBeenCalled();
  });

  it("does not look a gene up by a name it lacks", async () => {
    const datasetGene = holding();
    await datasetExpression(DATASET, 9, { id: "G1", name: null, nameIsUnique: false }, reads({ datasetGene }));
    expect(datasetGene.mock.calls).toEqual([[15, "G1"]]);
  });

  it("says when the dataset holds the gene but stores no expression for it", async () => {
    const r = reads({
      counts: vi.fn(async () => {
        throw new NoStoredExpressionError("AT1G01010");
      }),
    });
    expect(await datasetExpression(DATASET, 9, GENE, r)).toEqual({
      status: "no counts",
      message: "AT1G01010 has no stored expression in this dataset.",
    });
  });

  it("gives a damaged count file as that dataset's error, with no numbers", async () => {
    const r = reads({
      counts: vi.fn(async () => {
        throw new Error("Its count file is not valid JSON.");
      }),
    });
    expect(await datasetExpression(DATASET, 9, GENE, r)).toEqual({
      status: "error",
      message: "Its count file is not valid JSON.",
    });
  });

  it("gives a failed gene or cell read as that dataset's error", async () => {
    const genes = reads({ datasetGene: vi.fn(async () => Promise.reject(new Error("The dataset's genes could not be read; try again."))) });
    expect(await datasetExpression(DATASET, 9, GENE, genes)).toEqual({
      status: "error",
      message: "The dataset's genes could not be read; try again.",
    });
    const cells = reads({ cells: vi.fn(async () => Promise.reject(new Error("The dataset's cells could not be read; try again."))) });
    expect((await datasetExpression(DATASET, 9, GENE, cells)).status).toBe("error");
  });
});

describe("readBrowserGene", () => {
  /** A build whose gene AT1G01010 is named `name`, with `named` genes of that name and `ided`
   * genes whose ID it is, ignoring case. */
  const build = (named: number, ided: number, name = "NAC001") =>
    fakeSupabase((_t, calls) =>
      has(calls, "eq", "gene_id", "AT1G01010")
        ? { data: [{ gene_id: "AT1G01010", gene_name: name }] }
        : { count: calls.some((c) => c[0] === "ilike" && c[1] === "gene_name") ? named : ided },
    );

  it("reads the build's gene, its name belonging to it alone when no other gene has it as a name or an ID", async () => {
    const { supabase, queries } = build(1, 0);
    expect(await readBrowserGene(supabase, 4, "AT1G01010")).toEqual({ id: "AT1G01010", name: "NAC001", nameIsUnique: true });
    for (const column of ["gene_name", "gene_id"]) {
      const counted = queries.find((q) => has(q.calls, "ilike", column, "NAC001"))!.calls;
      expect(has(counted, "eq", "browser_build_id", 4)).toBe(true);
    }
  });

  it("does not let a name another gene shares, or another gene's ID, stand for the gene", async () => {
    expect((await readBrowserGene(build(2, 0).supabase, 4, "AT1G01010"))?.nameIsUnique).toBe(false);
    expect((await readBrowserGene(build(1, 1).supabase, 4, "AT1G01010"))?.nameIsUnique).toBe(false);
  });

  it("matches the name literally, its wildcard characters escaped", async () => {
    const { supabase, queries } = build(1, 0, "abc_1%");
    await readBrowserGene(supabase, 4, "AT1G01010");
    expect(queries.some((q) => has(q.calls, "ilike", "gene_name", "abc\\_1\\%"))).toBe(true);
  });

  it("gives null for a feature that is not one of the build's genes, and no name search for a nameless gene", async () => {
    expect(await readBrowserGene(fakeSupabase(() => ({ data: [] })).supabase, 4, "X")).toBeNull();
    const { supabase, queries } = fakeSupabase(() => ({ data: [{ gene_id: "G1", gene_name: null }] }));
    expect(await readBrowserGene(supabase, 4, "G1")).toEqual({ id: "G1", name: null, nameIsUnique: false });
    expect(queries).toHaveLength(1);
  });

  it("says when the gene cannot be looked up", async () => {
    const { supabase } = fakeSupabase(() => ({ error: { message: "boom" } }));
    await expect(readBrowserGene(supabase, 4, "G1")).rejects.toThrow("The gene could not be looked up.");
  });
});

describe("datasetPageReads", () => {
  it("finds a gene as the dataset spells it, with the dataset pages' gene search, as a whole name ignoring case", async () => {
    client.searchGenes.mockResolvedValue(["At1g01010", "At1g01010.2"]);
    const r = datasetPageReads();
    expect(await r.datasetGene(15, "AT1G01010")).toBe("At1g01010");
    expect(client.searchGenes).toHaveBeenCalledWith(15, "AT1G01010", 10);
    expect(await r.datasetGene(15, "AT1G0101")).toBeNull(); // a prefix is not the gene
  });

  it("says when the dataset's genes cannot be read", async () => {
    client.searchGenes.mockRejectedValue(new Error("searchGenes failed: boom"));
    await expect(datasetPageReads().datasetGene(15, "G1")).rejects.toThrow("The dataset's genes could not be read; try again.");
  });

  it("reads counts with the dataset pages' count reader", () => {
    expect(datasetPageReads().counts).toBe(client.fetchGeneCounts);
  });

  it("reads each cell's cluster in cell order and the clusters with the dataset pages' reads, once per dataset", async () => {
    client.fetchCells.mockResolvedValue([{ cluster_ordinal: 1 }, { cluster_ordinal: 0 }]);
    client.fetchClusters.mockResolvedValue(CLUSTERS);
    const r = datasetPageReads();
    expect(await r.cells(15)).toEqual({ ordinals: [1, 0], clusters: CLUSTERS });
    await r.cells(15);
    expect(client.fetchCells.mock.calls).toEqual([[15]]);
    expect(client.fetchClusters.mock.calls).toEqual([[15]]);
  });

  it("reads a dataset's cells again after a failed read", async () => {
    client.fetchCells.mockReset().mockRejectedValueOnce(new Error("fetchCells failed: boom")).mockResolvedValue([]);
    client.fetchClusters.mockResolvedValue([]);
    const r = datasetPageReads();
    await expect(r.cells(15)).rejects.toThrow("The dataset's cells could not be read; try again.");
    await expect(r.cells(15)).resolves.toEqual({ ordinals: [], clusters: [] });
    expect(client.fetchCells).toHaveBeenCalledTimes(2);
  });
});
