/** Whether a browser gene is an HPI gene candidate, matched as the Genes page links candidates to
 * the browser: on the candidate's gene short ID, else on its own gene key. */

import type { SupabaseClient } from "@supabase/supabase-js";

import type { Database } from "@/lib/database.types";

export interface Candidate {
  /** The candidate's own gene key, which the Genes page searches. */
  gene: string;
  status: string;
  category: string | null;
}

/** The gene's candidate, or null when it is not one. */
export async function readCandidate(supabase: SupabaseClient<Database>, geneId: string): Promise<Candidate | null> {
  const [byShortId, byGene] = await Promise.all([
    supabase
      .from("gene_candidates")
      .select("gene, status, category, genes!inner(short_id)")
      .eq("genes.short_id", geneId)
      .is("deleted_at", null)
      .order("gene")
      .limit(1),
    supabase.from("gene_candidates").select("gene, status, category").eq("gene", geneId).is("deleted_at", null).limit(1),
  ]);
  const error = byShortId.error ?? byGene.error;
  if (error) throw new Error("The candidate status could not be read.", { cause: error });
  const row = byShortId.data?.[0] ?? byGene.data?.[0];
  return row ? { gene: row.gene, status: row.status, category: row.category } : null;
}

/** Longest linked gene the Genes page searches; gene keys are far shorter. */
const MAX_LINKED_GENE = 200;

/** The Genes page searching one candidate. */
export function genesPageLink(gene: string): string {
  return `/app/genes?gene=${encodeURIComponent(gene)}`;
}

/** The gene a Genes page address (`?gene=`) asks to search, or "" for none. */
export function linkedCandidate(search: string): string {
  const gene = new URLSearchParams(search).get("gene")?.trim() ?? "";
  return gene.length <= MAX_LINKED_GENE ? gene : "";
}
