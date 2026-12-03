/** The Bloom gene a member clicked in JBrowse, read from the session's selection. */

export interface SelectedGene {
  assembly: string;
  gene: string;
}

interface SelectionSession {
  selection?: unknown;
  focusedViewId?: string;
  views: { id?: string; type: string; assemblyNames?: string[] }[];
}

const LINEAR = "LinearGenomeView";

const isFeature = (v: unknown): v is { get: (key: string) => unknown } =>
  typeof v === "object" && v !== null && typeof (v as { get?: unknown }).get === "function";

/** The clicked feature's `gene_id` (Bloom's gene files carry it on genes, transcripts and their
 * parts) in a Bloom genome: the focused view's genome, or the only one open when no view has focus.
 * Null otherwise, and when the focused view is not a linear one (a synteny view, say), whose
 * genome the click cannot be told from. */
export function selectedGene(session: SelectionSession | null, bloomBuilds: Record<string, number>): SelectedGene | null {
  const feature = session?.selection;
  if (!session || !isFeature(feature)) return null;
  const raw = feature.get("gene_id");
  const gene = (Array.isArray(raw) ? raw[0] : raw);
  if (typeof gene !== "string" || !gene.trim()) return null;

  const linear = session.views.filter((v) => v.type === LINEAR);
  const focused = linear.find((v) => v.id !== undefined && v.id === session.focusedViewId);
  if (session.focusedViewId && !focused) return null;
  const genomes = [...new Set((focused ? [focused] : linear).flatMap((v) => v.assemblyNames ?? []))];
  if (genomes.length !== 1 || bloomBuilds[genomes[0]] === undefined) return null;
  return { assembly: genomes[0], gene: gene.trim() };
}

/** How much of the gene panel may be scrolled past before a click brings it back, in pixels. */
const PANEL_HIDDEN_PX = 64;
/** The room left above the panel when it is brought back, in pixels. */
const PANEL_MARGIN_PX = 16;

/** How far to scroll so the gene panel, `top` pixels below the screen's top, is back in view:
 * up to just above it once more than a little of it is scrolled past, else 0. */
export const panelScroll = (top: number) => (top < -PANEL_HIDDEN_PX ? Math.round(top) - PANEL_MARGIN_PX : 0);
