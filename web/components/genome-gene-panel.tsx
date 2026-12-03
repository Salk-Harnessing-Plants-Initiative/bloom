"use client";

import Link from "next/link";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { ClusterRow } from "@/components/expression-lib/cluster-expression";
import { genomeLabel } from "@/lib/jbrowse/bloom-genomes";
import { addDataset, chooseDatasets, readVersionDatasets, type BrowserDataset } from "@/lib/jbrowse/browser-datasets";
import { genesPageLink, readCandidate, type Candidate } from "@/lib/jbrowse/gene-candidate";
import {
  datasetExpression,
  datasetPageReads,
  readBrowserGene,
  type BrowserGene,
  type DatasetExpression,
} from "@/lib/jbrowse/gene-expression";
import { orthobrowserLink } from "@/lib/jbrowse/gene-links";
import type { SelectedGene } from "@/lib/jbrowse/selected-gene";
import { createClientSupabaseClient } from "@/lib/supabase/client";

const LINK = "rounded border border-lime-600 px-1.5 py-0.5 text-lime-700 hover:bg-lime-50";
const BUTTON = "rounded border border-stone-300 px-2 py-0.5 hover:bg-stone-50 disabled:opacity-50";

const reason = (err: unknown) => (err instanceof Error ? err.message : String(err));
const percent = (share: number) => `${(share * 100).toFixed(1)}%`;
const clusterLabel = (row: ClusterRow) =>
  row.ordinal === null ? "No cluster" : row.name && row.name !== row.cluster_id ? `${row.cluster_id} · ${row.name}` : row.cluster_id;
const byNumber = new Intl.Collator(undefined, { numeric: true });
/** Clusters by ID with numbers in numeric order (c2 before c10), cells in no cluster last. */
export const clusterOrder = (rows: readonly ClusterRow[]) =>
  [...rows].sort((a, b) =>
    a.cluster_id === null || b.cluster_id === null
      ? Number(a.cluster_id === null) - Number(b.cluster_id === null)
      : byNumber.compare(a.cluster_id, b.cluster_id),
  );

type Loading<T> = { state: "loading" } | { state: "done"; value: T } | { state: "failed"; message: string };

/** Runs `read` whenever `key` changes, dropping answers for an earlier key. */
function useRead<T>(key: string | null, read: () => Promise<T>): Loading<T> | null {
  const [result, setResult] = useState<{ key: string; value: Loading<T> } | null>(null);
  const readRef = useRef(read);
  readRef.current = read;
  useEffect(() => {
    if (key === null) return;
    let live = true;
    readRef.current().then(
      (value) => live && setResult({ key, value: { state: "done", value } }),
      (err) => live && setResult({ key, value: { state: "failed", message: reason(err) } }),
    );
    return () => {
      live = false;
    };
  }, [key]);
  if (key === null) return null;
  return result?.key === key ? result.value : { state: "loading" };
}

/** Bloom's information on the gene selected in the browser: HPI candidate status, orthologs, and
 * its single-cell expression per cluster in each shown dataset. */
export function GenomeGenePanel({
  selected,
  bloomBuilds,
  datasetIds,
  onDatasetsChange,
  onBusyChange,
}: {
  selected: SelectedGene | null;
  bloomBuilds: Record<string, number>;
  /** The datasets the address names; empty shows the newest on the version. */
  datasetIds: number[];
  onDatasetsChange: (ids: number[]) => void;
  /** Told, before the page paints, when the panel starts and stops reading, so the page can hold
   * its height meanwhile instead of shrinking and regrowing. */
  onBusyChange?: (busy: boolean) => void;
}) {
  const supabase = useMemo(() => createClientSupabaseClient(), []);
  const reads = useMemo(() => datasetPageReads(), []);
  const buildId = selected ? bloomBuilds[selected.assembly] : undefined;
  const geneKey = selected && buildId !== undefined ? `${buildId}\n${selected.gene}` : null;

  const gene = useRead(geneKey, () => readBrowserGene(supabase, buildId!, selected!.gene));
  const version = useRead(buildId === undefined ? null : String(buildId), () => readVersionDatasets(supabase, buildId!));
  const candidate = useRead(geneKey, () => readCandidate(supabase, selected!.gene));

  // The dataset tables still reading, by key.
  const [reading, setReading] = useState<string[]>([]);
  const onReading = useCallback(
    (key: string, on: boolean) =>
      setReading((now) => (on ? (now.includes(key) ? now : [...now, key]) : now.includes(key) ? now.filter((k) => k !== key) : now)),
    [],
  );
  const busy =
    gene?.state === "loading" ||
    (gene?.state === "done" && gene.value !== null && (version?.state === "loading" || reading.length > 0));
  useLayoutEffect(() => onBusyChange?.(busy), [busy, onBusyChange]);

  if (!selected) {
    return <Placeholder>Click a gene in a Bloom genome to see Bloom&apos;s information on it.</Placeholder>;
  }
  if (gene?.state === "done" && gene.value === null) {
    // A feature of another track, or one without a Bloom gene.
    return <Placeholder>{selected.gene} is not one of Bloom&apos;s genes in {genomeLabel(selected.assembly)}.</Placeholder>;
  }
  if (gene?.state === "failed") return <Placeholder failed>{gene.message}</Placeholder>;
  if (gene?.state !== "done" || !gene.value) return <Placeholder>Looking up {selected.gene}…</Placeholder>;

  return (
    <section
      aria-label={`Bloom's information on ${gene.value.id}`}
      className="min-h-[9rem] space-y-2 rounded border border-stone-200 bg-white p-3 text-sm"
    >
      {/* Stays in view while the strip scrolls down to later datasets. */}
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-stone-100 bg-white pb-1">
        <h2 className="font-semibold text-stone-800">
          {gene.value.id}
          {gene.value.name && gene.value.name !== gene.value.id ? ` (${gene.value.name})` : ""}
          <span className="font-normal text-stone-500"> · {genomeLabel(selected.assembly)}</span>
        </h2>
        <CandidateStatus candidate={candidate} />
        <Link href={orthobrowserLink(gene.value.id)} className={LINK}>
          Orthologs
        </Link>
      </div>
      {version?.state === "failed" && <p className="text-red-700">{version.message}</p>}
      {version?.state === "loading" && <p className="text-stone-500">Reading the genome version&apos;s datasets…</p>}
      {version?.state === "done" && (
        <Datasets
          gene={gene.value}
          versionId={version.value.versionId}
          available={version.value.datasets}
          datasetIds={datasetIds}
          onDatasetsChange={onDatasetsChange}
          onReading={onReading}
          read={(dataset) => datasetExpression(dataset, version.value.versionId, gene.value!, reads)}
        />
      )}
    </section>
  );
}

/** The panel's frame while no gene is shown, as tall as the smallest card (both 9rem), so the
 * browser below keeps its place. */
function Placeholder({ children, failed = false }: { children: ReactNode; failed?: boolean }) {
  return (
    <p
      className={`flex min-h-[9rem] items-center justify-center rounded border border-dashed border-stone-300 p-3 text-sm ${failed ? "text-red-700" : "text-stone-500"}`}
    >
      {children}
    </p>
  );
}

function CandidateStatus({ candidate }: { candidate: Loading<Candidate | null> | null }) {
  if (!candidate || candidate.state === "loading") return <span className="text-stone-500">Checking candidates…</span>;
  if (candidate.state === "failed") return <span className="text-red-700">{candidate.message}</span>;
  if (!candidate.value) return <span className="text-stone-600">Not an HPI gene candidate.</span>;
  const { gene, status, category } = candidate.value;
  return (
    <span className="text-stone-700">
      HPI gene candidate: {status}
      {category ? ` · ${category}` : ""}{" "}
      <Link href={genesPageLink(gene)} className={LINK}>
        Genes page
      </Link>
    </span>
  );
}

function Datasets({
  gene,
  versionId,
  available,
  datasetIds,
  onDatasetsChange,
  onReading,
  read,
}: {
  gene: BrowserGene;
  versionId: number;
  available: BrowserDataset[];
  datasetIds: number[];
  onDatasetsChange: (ids: number[]) => void;
  onReading: (key: string, on: boolean) => void;
  read: (dataset: BrowserDataset) => Promise<DatasetExpression>;
}) {
  const { chosen, notes } = chooseDatasets(available, datasetIds);
  const shownIds = chosen.map((d) => d.id);
  const others = available.filter((d) => !shownIds.includes(d.id));
  const [picked, setPicked] = useState<number | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  // The dataset just added, brought into view once its table is in.
  const [added, setAdded] = useState<number | null>(null);
  const pick = others.find((d) => d.id === picked) ?? others[0];

  if (available.length === 0) return <p className="text-stone-600">No single-cell dataset records this genome version.</p>;
  return (
    <div className="space-y-2">
      {notes.map((note) => (
        <p key={note} className="text-red-700">
          {note}
        </p>
      ))}
      {others.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Single-cell dataset"
            className="rounded border border-stone-300 px-2 py-0.5"
            value={pick?.id ?? ""}
            onChange={(e) => setPicked(Number(e.target.value))}
          >
            {others.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
                {d.cells !== null ? ` (${d.cells.toLocaleString()} cells)` : ""}
              </option>
            ))}
          </select>
          <button type="button" className={BUTTON} disabled={!pick} onClick={() => (setRefused(null), onDatasetsChange([pick!.id]))}>
            Show instead
          </button>
          <button
            type="button"
            className={BUTTON}
            disabled={!pick}
            onClick={() => {
              const next = addDataset(shownIds, pick!.id);
              setRefused(next.refused);
              if (!next.refused) {
                setAdded(pick!.id);
                onDatasetsChange(next.ids);
              }
            }}
          >
            Add
          </button>
          {refused && <span className="text-red-700">{refused}</span>}
        </div>
      )}
      <div className="space-y-2">
        {chosen.map((dataset) => (
          <DatasetTable
            key={`${dataset.id}\n${gene.id}\n${versionId}`}
            dataset={dataset}
            gene={gene}
            read={read}
            reveal={dataset.id === added}
            onReading={onReading}
            onRemove={
              chosen.length > 1 ? () => (setRefused(null), onDatasetsChange(shownIds.filter((id) => id !== dataset.id))) : undefined
            }
          />
        ))}
      </div>
    </div>
  );
}

function DatasetTable({
  dataset,
  gene,
  read,
  onRemove,
  reveal = false,
  onReading,
}: {
  dataset: BrowserDataset;
  gene: BrowserGene;
  read: (dataset: BrowserDataset) => Promise<DatasetExpression>;
  onRemove?: () => void;
  /** Scrolls this dataset into view once read: it was just added, maybe below the panel's fold. */
  reveal?: boolean;
  onReading?: (key: string, on: boolean) => void;
}) {
  const readKey = `${dataset.id}\n${gene.id}`;
  const result = useRead(readKey, () => read(dataset));
  const expression = result?.state === "done" ? result.value : null;
  const box = useRef<HTMLDivElement>(null);
  const readState = result?.state ?? "loading";
  useLayoutEffect(() => {
    onReading?.(readKey, readState === "loading");
    return () => onReading?.(readKey, false);
  }, [readKey, readState, onReading]);
  useEffect(() => {
    if (reveal && readState !== "loading") box.current?.scrollIntoView?.({ block: "nearest", behavior: "smooth" });
  }, [reveal, readState]);
  const title = <h3 className="font-medium text-stone-800">{dataset.name}</h3>;
  const remove = onRemove && (
    <button type="button" className="ml-auto text-stone-500 hover:text-stone-800" aria-label={`Stop showing ${dataset.name}`} onClick={onRemove}>
      ×
    </button>
  );

  const rows = expression?.status === "rows" ? clusterOrder(expression.rows) : [];
  const clusterCount = rows.filter((row) => row.ordinal !== null).length;
  const measures: [string, (row: ClusterRow) => string][] = [
    ["Cells", (row) => row.cells.toLocaleString()],
    ["% expressing", (row) => percent(row.share)],
    [`Mean (all cells${dataset.units ? `, ${dataset.units}` : ""})`, (row) => row.mean.toFixed(3)],
  ];

  // Without a table to show, the dataset takes one line.
  if (expression?.status !== "rows") {
    const note =
      !result || result.state === "loading"
        ? { text: "Reading expression…", failed: false }
        : result.state === "failed"
          ? { text: result.message, failed: true }
          : { text: expression!.message, failed: expression!.status === "error" };
    return (
      <div ref={box} className="flex w-full scroll-mt-12 items-baseline gap-2">
        {title}
        <p className={note.failed ? "text-red-700" : "text-stone-500"}>{note.text}</p>
        {remove}
      </div>
    );
  }
  return (
    <div ref={box} className="min-w-0 scroll-mt-12 rounded border border-stone-200 p-2">
      <div className="mb-1 flex items-center gap-2">
        {title}
        {/* The number of clusters ("No cluster" isn't one), as the table may scroll past the edge. */}
        <span className="text-stone-500">
          {clusterCount} {clusterCount === 1 ? "cluster" : "clusters"}
        </span>
        <Link
          href={`/app/expression/${dataset.speciesId}/${dataset.id}?gene=${encodeURIComponent(expression.geneName)}`}
          className={LINK}
        >
          UMAP
        </Link>
        {remove}
      </div>
      {/* One column per cluster, so the table stays a few rows tall and scrolls sideways. */}
      <div className="overflow-x-auto">
        <table className="text-right tabular-nums">
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 bg-white shadow-[1px_0_0_#e7e5e4] pr-3 text-left font-normal text-stone-500">
                Cluster
              </th>
              {rows.map((row) => (
                <th key={row.ordinal ?? "none"} scope="col" className="whitespace-nowrap px-2 font-medium text-stone-700">
                  {clusterLabel(row)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {measures.map(([label, value]) => (
              <tr key={label}>
                <th
                  scope="row"
                  className="sticky left-0 whitespace-nowrap bg-white pr-3 text-left font-normal text-stone-500 shadow-[1px_0_0_#e7e5e4]"
                >
                  {label}
                </th>
                {rows.map((row) => (
                  <td key={row.ordinal ?? "none"} className="px-2">
                    {value(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
