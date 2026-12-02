/** A browser gene's single-cell expression per cluster in one dataset, read in the browser with the
 * member's login: the same count reader and per-cluster numbers as the dataset pages. */

import type { SupabaseClient } from "@supabase/supabase-js";

import { clusterExpression, type ClusterRow } from "@/components/expression-lib/cluster-expression";
import { NoStoredExpressionError, readGeneCounts } from "@/components/expression-lib/gene-counts";
import { resolveLinkedGenes } from "@/components/expression-lib/linked-genes";
import type { Database } from "@/lib/database.types";

import type { BrowserDataset } from "./browser-datasets";

type Client = SupabaseClient<Database>;

/** A gene of the open build: its ID, its name, and whether no other gene of the build has that name. */
export interface BrowserGene {
  id: string;
  name: string | null;
  nameIsUnique: boolean;
}

type Cluster = { ordinal: number; cluster_id: string; name: string | null };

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

/** The reads against Supabase; each dataset's cells and clusters are read once per page. */
export function supabaseExpressionReads(supabase: Client): ExpressionReads {
  const cellReads = new Map<number, Promise<{ ordinals: number[]; clusters: Cluster[] }>>();
  return {
    // The dataset pages' rule for a linked gene, so the panel and the UMAP page agree.
    async datasetGene(datasetId, name) {
      const found = await resolveLinkedGenes([name], async (q, lim) => {
        const { data, error } = await supabase.rpc("scrna_gene_search", { ds_id: datasetId, q, lim });
        if (error) throw error;
        return (data ?? []).map((row) => row.gene_name);
      });
      if (found.failed.length) throw new Error("The dataset's genes could not be read; try again.");
      return found.genes[0] ?? null;
    },
    counts: (datasetId, geneName, cellCount) => readGeneCounts(supabase, datasetId, geneName, cellCount),
    cells(datasetId) {
      let read = cellReads.get(datasetId);
      if (!read) {
        read = Promise.all([
          supabase.rpc("scrna_cell_arrays", { ds_id: datasetId }),
          supabase.from("scrna_clusters").select("ordinal, cluster_id, name").eq("dataset_id", datasetId),
        ]).then(([cells, clusters]) => {
          if (cells.error || clusters.error) throw new Error("The dataset's cells could not be read; try again.");
          return {
            ordinals: ((cells.data ?? []) as { cluster_ordinal: number }[]).map((c) => c.cluster_ordinal),
            clusters: (clusters.data ?? []) as Cluster[],
          };
        });
        read.catch(() => cellReads.delete(datasetId));
        cellReads.set(datasetId, read);
      }
      return read;
    },
  };
}

/** The selected gene in a build: its name, and whether that name is the build's only such name.
 * Null when the build has no gene with this ID (a feature of another track, say). */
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
  const { count, error: countError } = await supabase
    .from("genome_browser_genes")
    .select("gene_id", { count: "exact", head: true })
    .eq("browser_build_id", buildId)
    .eq("gene_name", row.gene_name);
  if (countError) throw new Error("The gene could not be looked up.", { cause: countError });
  return { id: row.gene_id, name: row.gene_name, nameIsUnique: count === 1 };
}
