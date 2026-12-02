import { redirect } from "next/navigation";

import { GenomeBrowserView } from "@/components/genome-browser-view";
import {
  INVALID_LINK_MESSAGE,
  notOfferedMessage,
  pageNotes,
  parseGenomeVersion,
} from "@/lib/jbrowse/bloom-genomes";
import { geneLinkRedirect, loadBrowserConfig, placePicks, whyNotOffered } from "@/lib/jbrowse/bloom-genomes-server";
import { DATASETS_PARAM, datasetsAddress, parseDatasetsParam } from "@/lib/jbrowse/browser-datasets";
import type { PicksPlan } from "@/lib/jbrowse/several-genes";
import { createServerSupabaseClient } from "@/lib/supabase/server";

export default async function GenomeBrowser({
  searchParams,
}: {
  searchParams: Promise<Record<"genome" | "loc" | "missing" | "genes" | "datasets", string | string[] | undefined>>;
}) {
  const supabase = await createServerSupabaseClient();
  const loaded = await loadBrowserConfig(supabase);

  const params = await searchParams;
  const first = (key: "genome" | "loc" | "missing" | "genes" | typeof DATASETS_PARAM) =>
    ((Array.isArray(params[key]) ? params[key][0] : params[key]) ?? "").trim();
  const link = first("genome");
  const missing = first("missing");
  let linkNotice: string | null = missing && link ? `${missing} is not among ${link}'s genes; showing the whole genome.` : null;

  // A Bloom genome has no gene index inside JBrowse: a gene in `loc` is placed here instead.
  let geneRedirect: string | null = null;
  try {
    geneRedirect = await geneLinkRedirect(supabase, loaded, link, first("loc"));
  } catch (err) {
    console.error("[genome browser]", err);
    linkNotice = `${first("loc")} could not be looked up in ${link}.`;
  }
  // The datasets a single-cell page's link names stay with the gene's region.
  if (geneRedirect) redirect(datasetsAddress(geneRedirect, parseDatasetsParam(first(DATASETS_PARAM))));

  let picks: PicksPlan | null = null;
  try {
    picks = await placePicks(supabase, loaded, link, first("genes"));
  } catch (err) {
    console.error("[genome browser]", err);
    linkNotice = `The picked genes could not be looked up in ${link}.`;
  }

  if (link && !loaded.error && !loaded.config.assemblies.some((a) => a.name === link)) {
    if (!parseGenomeVersion(link)) {
      linkNotice = INVALID_LINK_MESSAGE;
    } else {
      try {
        const reason = await whyNotOffered(supabase, link);
        linkNotice = reason ? notOfferedMessage(link, reason) : `${link} could not be opened.`;
      } catch (err) {
        console.error("[genome browser]", err);
        linkNotice = `${link} could not be checked.`;
      }
    }
  }

  return (
    <div className="space-y-2">
      {pageNotes(loaded.error, linkNotice, ...(picks?.notes ?? [])).map((note) => (
        <p key={note} className="px-4 text-sm text-red-700">
          {note}
        </p>
      ))}
      <GenomeBrowserView loaded={loaded} picks={picks} />
    </div>
  );
}
