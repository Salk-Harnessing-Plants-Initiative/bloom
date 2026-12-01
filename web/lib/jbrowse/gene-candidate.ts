/** Whether a browser gene is an HPI gene candidate, matched on the candidate's gene short ID. */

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
  const { data, error } = await supabase
    .from("gene_candidates")
    .select("gene, status, category, genes!inner(short_id)")
    .eq("genes.short_id", geneId)
    .is("deleted_at", null)
    .order("gene")
    .limit(1);
  if (error) throw new Error("The candidate status could not be read.", { cause: error });
  const row = (data as { gene: string; status: string; category: string | null }[] | null)?.[0];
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
