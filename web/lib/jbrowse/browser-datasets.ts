/** Which single-cell datasets the genome browser shows for a genome version: the ones the address
 * names (`?datasets=`), else the most recently loaded. */

import type { SupabaseClient } from "@supabase/supabase-js";

import type { Database } from "@/lib/database.types";

export const MAX_SHOWN_DATASETS = 4;
export const DATASETS_PARAM = "datasets";

/** Longest dataset ID read from an address; IDs are far shorter. */
const MAX_ID_DIGITS = 12;

export interface BrowserDataset {
  id: number;
  name: string;
  speciesId: number;
  versionId: number | null;
  cells: number | null;
  units: string | null;
}

/** Dataset IDs in an address, in order, each once; anything not a positive whole number is skipped. */
export function parseDatasetsParam(value: string | null): number[] {
  const ids: number[] = [];
  for (const part of (value ?? "").split(",")) {
    const text = part.trim();
    if (!/^[1-9]\d*$/.test(text) || text.length > MAX_ID_DIGITS) continue;
    const id = Number(text);
    if (!ids.includes(id)) ids.push(id);
  }
  return ids;
}

/** The named datasets found on the version (up to the limit), else the newest; a note for each
 * named one not found, and for those past the limit. `available` is newest first. */
export function chooseDatasets(
  available: BrowserDataset[],
  wanted: number[],
): { chosen: BrowserDataset[]; notes: string[] } {
  const byId = new Map(available.map((d) => [d.id, d]));
  const notes = wanted
    .filter((id) => !byId.has(id))
    .map((id) => `Dataset ${id} is not on this genome version, or you cannot see it, so it is not shown.`);
  const found = wanted.flatMap((id) => byId.get(id) ?? []);
  const named = found.slice(0, MAX_SHOWN_DATASETS);
  const over = found.slice(MAX_SHOWN_DATASETS).map((d) => d.name);
  if (over.length) {
    notes.push(`At most ${MAX_SHOWN_DATASETS} datasets are shown at once, so ${over.join(", ")} ${over.length > 1 ? "are" : "is"} not.`);
  }
  return { chosen: named.length ? named : available.slice(0, 1), notes };
}

/** The shown datasets with one more, unless the limit is reached. */
export function addDataset(ids: number[], id: number): { ids: number[]; refused: string | null } {
  if (ids.includes(id)) return { ids, refused: null };
  if (ids.length >= MAX_SHOWN_DATASETS) {
    return { ids, refused: `At most ${MAX_SHOWN_DATASETS} datasets can be shown at once.` };
  }
  return { ids: [...ids, id], refused: null };
}

/** `href` (path and query) with its datasets set to `ids`, or without them when none. */
export function datasetsAddress(href: string, ids: number[]): string {
  const url = new URL(href, "http://bloom.invalid");
  if (ids.length) url.searchParams.set(DATASETS_PARAM, ids.join(","));
  else url.searchParams.delete(DATASETS_PARAM);
  return `${url.pathname}${url.search}${url.hash}`;
}

/** `href` with the datasets named in `search` (the current address's query), so moving the
 * views does not drop them. */
export function withShownDatasets(href: string, search: string): string {
  return datasetsAddress(href, parseDatasetsParam(new URLSearchParams(search).get(DATASETS_PARAM)));
}

/** A browser build's genome version and its single-cell datasets, newest first. */
export async function readVersionDatasets(
  supabase: SupabaseClient<Database>,
  buildId: number,
): Promise<{ versionId: number; datasets: BrowserDataset[] }> {
  const { data: build, error: buildError } = await supabase
    .from("genome_browser_builds")
    .select("version_id")
    .eq("id", buildId)
    .maybeSingle();
  if (buildError || !build) throw new Error("The genome version's datasets could not be read.");
  const { data, error } = await supabase
    .from("scrna_datasets")
    .select("id, name, species_id, genome_version_id, n_cells, expression_units")
    .eq("genome_version_id", build.version_id)
    .is("deleted_at", null)
    .order("ingested_at", { ascending: false, nullsFirst: false })
    .order("id", { ascending: false });
  if (error) throw new Error("The genome version's datasets could not be read.");
  return {
    versionId: build.version_id,
    datasets: (data ?? []).map((d) => ({
      id: d.id,
      name: d.name,
      speciesId: d.species_id,
      versionId: d.genome_version_id,
      cells: d.n_cells,
      units: d.expression_units,
    })),
  };
}
