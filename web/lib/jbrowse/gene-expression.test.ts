import { describe, expect, it, vi } from "vitest";

import { NoStoredExpressionError } from "@/components/expression-lib/gene-counts";

import type { BrowserDataset } from "./browser-datasets";
import { datasetExpression, type BrowserGene, type ExpressionReads } from "./gene-expression";

const DATASET: BrowserDataset = { id: 15, name: "Roots", speciesId: 1, versionId: 9, cells: 4, units: "log1p" };
const GENE: BrowserGene = { id: "AT1G01010", name: "NAC001", nameIsUnique: true };
const CLUSTERS = [
  { ordinal: 0, cluster_id: "0", name: "Cortex" },
  { ordinal: 1, cluster_id: "1", name: null },
];

function reads(over: Partial<ExpressionReads> = {}): ExpressionReads {
  return {
    datasetGenes: vi.fn(async (_id: number, names: string[]) => names.filter((n) => n === "AT1G01010")),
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

  it("does not read a dataset on another genome version", async () => {
    const r = reads();
    expect(await datasetExpression(DATASET, 10, GENE, r)).toEqual({
      status: "other version",
      message: "This dataset is on another genome version.",
    });
    expect(r.datasetGenes).not.toHaveBeenCalled();
  });

  it("matches the gene by ID first", async () => {
    const r = reads({ datasetGenes: vi.fn(async () => ["NAC001", "AT1G01010"]) });
    const got = await datasetExpression(DATASET, 9, GENE, r);
    expect(got.status === "rows" && got.geneName).toBe("AT1G01010");
  });

  it("matches by name when the dataset has no gene with the ID and only one browser gene has the name", async () => {
    const r = reads({ datasetGenes: vi.fn(async () => ["NAC001"]) });
    const got = await datasetExpression(DATASET, 9, GENE, r);
    expect(got.status === "rows" && got.geneName).toBe("NAC001");
    expect(r.counts).toHaveBeenCalledWith(15, "NAC001", 4);
  });

  it("never guesses: a name several browser genes share is not matched", async () => {
    const r = reads({ datasetGenes: vi.fn(async () => ["NAC001"]) });
    expect(await datasetExpression(DATASET, 9, { ...GENE, nameIsUnique: false }, r)).toEqual({
      status: "no counts",
      message: "AT1G01010 is not among this dataset's genes.",
    });
    expect(r.counts).not.toHaveBeenCalled();
  });

  it("does not look a gene up by a name it lacks", async () => {
    const r = reads({ datasetGenes: vi.fn(async () => []) });
    await datasetExpression(DATASET, 9, { id: "G1", name: null, nameIsUnique: false }, r);
    expect(r.datasetGenes).toHaveBeenCalledWith(15, ["G1"]);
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
    const genes = reads({ datasetGenes: vi.fn(async () => Promise.reject(new Error("The dataset's genes could not be read; try again."))) });
    expect(await datasetExpression(DATASET, 9, GENE, genes)).toEqual({
      status: "error",
      message: "The dataset's genes could not be read; try again.",
    });
    const cells = reads({ cells: vi.fn(async () => Promise.reject(new Error("The dataset's cells could not be read; try again."))) });
    expect((await datasetExpression(DATASET, 9, GENE, cells)).status).toBe("error");
  });
});
