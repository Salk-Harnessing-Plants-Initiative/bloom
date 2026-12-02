/** A browser gene's single-cell expression per cluster in one dataset, read in the browser with the
 * member's login: the same reads and per-cluster numbers as the dataset pages. */

import type { SupabaseClient } from "@supabase/supabase-js";

import { clusterExpression, type ClusterRow } from "@/components/expression-lib/cluster-expression";
import { NoStoredExpressionError } from "@/components/expression-lib/gene-counts";
import { resolveLinkedGenes } from "@/components/expression-lib/linked-genes";
import { fetchCells, fetchClusters, fetchGeneCounts, searchGenes } from "@/components/expression-lib/scrna-client";
import type { Database } from "@/lib/database.types";

import type { BrowserDataset } from "./browser-datasets";

type Client = SupabaseClient<Database>;

/** A gene of the open build: its ID, its name, and whether no other gene of the build has that
 * name, as its name or its ID, ignoring case (as datasets are matched). */
export interface BrowserGene {
  id: string;
  name: string | null;
  nameIsUnique: boolean;
}

type Cluster = Parameters<typeof clusterExpression>[2][number];

export type DatasetExpression =
  | { status: "rows"; geneName: string; rows: ClusterRow[] }
  | { status: "no counts" | "other version" | "error"; message: string };

/** What the expression needs read; Supabase-backed in the page, faked in tests. */
export interface ExpressionReads {
  /** `name` as the dataset spells it, matched as a whole name ignoring case, or null when the
   * dataset does not have it. */
  datasetGene: (datasetId: number, name: string) => Promise<string | null>;
  counts: (datasetId: number, geneName: string, cellCount: number) => Promise<Float32Array>;
  /** Each cell's cluster ordinal, in cell order, and the dataset's clusters. */
  cells: (datasetId: number) => Promise<{ ordinals: number[]; clusters: Cluster[] }>;
}

const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** The gene's per-cluster expression in `dataset`, or why there is none. Matched by ID, then by a
 * name only one browser gene has; never guessed. */
export async function datasetExpression(
  dataset: BrowserDataset,
  versionId: number,
  gene: BrowserGene,
  reads: ExpressionReads,
): Promise<DatasetExpression> {
  if (dataset.versionId !== versionId) {
    return { status: "other version", message: "This dataset is on another genome version." };
  }
  try {
    const byName = gene.name && gene.nameIsUnique && gene.name !== gene.id ? gene.name : null;
    const geneName =
      (await reads.datasetGene(dataset.id, gene.id)) ?? (byName ? await reads.datasetGene(dataset.id, byName) : null);
    if (!geneName) return { status: "no counts", message: `${gene.id} is not among this dataset's genes.` };

    const { ordinals, clusters } = await reads.cells(dataset.id);
    const values = await reads.counts(dataset.id, geneName, ordinals.length);
    return { status: "rows", geneName, rows: clusterExpression(values, ordinals, clusters) };
  } catch (err) {
    if (err instanceof NoStoredExpressionError) return { status: "no counts", message: err.message };
    return { status: "error", message: message(err) };
  }
}

/** The dataset pages' own reads, so the panel and the UMAP page read a dataset the same way; each
 * dataset's cells and clusters are read once per page. */
export function datasetPageReads(): ExpressionReads {
  const cellReads = new Map<number, Promise<{ ordinals: number[]; clusters: Cluster[] }>>();
  return {
    async datasetGene(datasetId, name) {
      const found = await resolveLinkedGenes([name], (q, limit) => searchGenes(datasetId, q, limit));
      if (found.failed.length) throw new Error("The dataset's genes could not be read; try again.");
      return found.genes[0] ?? null;
    },
    counts: fetchGeneCounts,
    cells(datasetId) {
      let read = cellReads.get(datasetId);
      if (!read) {
        read = Promise.all([fetchCells(datasetId), fetchClusters(datasetId)]).then(
          ([cells, clusters]) => ({ ordinals: cells.map((c) => c.cluster_ordinal), clusters }),
          (err) => {
            throw new Error("The dataset's cells could not be read; try again.", { cause: err });
          },
        );
        read.catch(() => cellReads.delete(datasetId));
        cellReads.set(datasetId, read);
      }
      return read;
    },
  };
}

/** `text` as an ILIKE pattern matching only itself, ignoring case. */
const wholeText = (text: string) => text.replace(/[\\%_]/g, (c) => `\\${c}`);

/** The selected gene in a build: its name, and whether that name belongs to it alone — no other
 * gene of the build has it as a name or an ID, ignoring case. Null when the build has no gene with
 * this ID (a feature of another track, say). */
export async function readBrowserGene(supabase: Client, buildId: number, geneId: string): Promise<BrowserGene | null> {
  const { data, error } = await supabase
    .from("genome_browser_genes")
    .select("gene_id, gene_name")
    .eq("browser_build_id", buildId)
    .eq("gene_id", geneId)
    .limit(1);
  if (error) throw new Error("The gene could not be looked up.", { cause: error });
  const row = data?.[0];
  if (!row) return null;
  if (!row.gene_name) return { id: row.gene_id, name: null, nameIsUnique: false };
  const genesWith = (column: "gene_name" | "gene_id") =>
    supabase
      .from("genome_browser_genes")
      .select("gene_id", { count: "exact", head: true })
      .eq("browser_build_id", buildId)
      .ilike(column, wholeText(row.gene_name!));
  const [named, ided] = await Promise.all([genesWith("gene_name"), genesWith("gene_id")]);
  const countError = named.error ?? ided.error;
  if (countError) throw new Error("The gene could not be looked up.", { cause: countError });
  return { id: row.gene_id, name: row.gene_name, nameIsUnique: named.count === 1 && ided.count === 0 };
}
