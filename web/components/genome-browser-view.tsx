"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { GenomeGenePanel } from "@/components/genome-gene-panel";
import { GenomeGeneSearch } from "@/components/genome-gene-search";
import { GenomePicker } from "@/components/genome-picker";
import JBrowseClient from "@/components/jbrowse-client";
import type { LoadedBrowserConfig } from "@/lib/jbrowse/bloom-genomes";
import { DATASETS_PARAM, datasetsAddress, parseDatasetsParam, withShownDatasets } from "@/lib/jbrowse/browser-datasets";
import {
  contigLengths,
  goToGene,
  openAssemblies,
  openPicks,
  replaceViews,
  searchedGenomes,
  type BrowserSession,
} from "@/lib/jbrowse/browser-session";
import { browserLink, genomeLink, type GenePlace } from "@/lib/jbrowse/gene-links";
import { genomeChoices, viewsForGenome } from "@/lib/jbrowse/genome-choice";
import { bloomTracks } from "@/lib/jbrowse/launch";
import { panelScroll, selectedGene, type SelectedGene } from "@/lib/jbrowse/selected-gene";
import { picksLink, type PicksPlan } from "@/lib/jbrowse/several-genes";

const reason = (err: unknown) => (err instanceof Error ? err.message : String(err));

/** The gene search and JBrowse sharing JBrowse's session, so the search moves its views in place. */
export function GenomeBrowserView({ loaded, picks }: { loaded: LoadedBrowserConfig; picks: PicksPlan | null }) {
  const router = useRouter();
  const session = useRef<BrowserSession | null>(null);
  const [openGenomes, setOpenGenomes] = useState<string[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [defaultGenome, setDefaultGenome] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [selected, setSelected] = useState<SelectedGene | null>(null);
  // Read from the address once; the panel's picker changes it from then on.
  const [datasetIds, setDatasetIds] = useState<number[]>(() =>
    typeof window === "undefined" ? [] : parseDatasetsParam(new URLSearchParams(window.location.search).get(DATASETS_PARAM)),
  );
  const choices = useMemo(() => genomeChoices(loaded), [loaded]);
  const panelRef = useRef<HTMLDivElement>(null);
  // While the panel reads, the strip keeps the height it last settled at, so the browser below
  // doesn't slide up and back under the pointer between genes.
  const settledHeight = useRef(0);
  const panelBusy = useRef(false);
  const [heldHeight, setHeldHeight] = useState<number | null>(null);
  useEffect(() => {
    const strip = panelRef.current;
    if (!strip || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => {
      if (!panelBusy.current) settledHeight.current = strip.offsetHeight;
    });
    watch.observe(strip);
    return () => watch.disconnect();
  }, []);
  const onPanelBusy = useCallback((busy: boolean) => {
    panelBusy.current = busy;
    setHeldHeight(busy && settledHeight.current > 0 ? settledHeight.current : null);
  }, []);

  // A gene clicked in the browser below brings its panel back into view when scrolled past.
  useEffect(() => {
    if (!selected || !panelRef.current) return;
    const by = panelScroll(panelRef.current.getBoundingClientRect().top);
    if (by < 0) window.scrollBy({ top: by, behavior: "smooth" });
  }, [selected]);

  const onSelect = useCallback(() => {
    const next = selectedGene(session.current, loaded.bloomBuilds);
    setSelected((now) => (now?.assembly === next?.assembly && now?.gene === next?.gene ? now : next));
  }, [loaded.bloomBuilds]);
  const onDatasetsChange = useCallback((ids: number[]) => {
    setDatasetIds(ids);
    window.history.replaceState(null, "", datasetsAddress(window.location.pathname + window.location.search, ids));
  }, []);

  const refresh = useCallback(() => {
    const next = openAssemblies(session.current);
    setOpenGenomes((now) => (now.join("\n") === next.join("\n") ? now : next));
    // A gene of a genome no longer open is no longer shown.
    setSelected((now) => (now && !next.includes(now.assembly) ? null : now));
  }, []);
  const onSession = useCallback(
    (s: BrowserSession) => {
      session.current = s;
      setReady(true);
      refresh();
    },
    [refresh],
  );
  const onGoTo = useCallback(
    (place: GenePlace) => {
      setProblem(null);
      if (!session.current) {
        router.push(browserLink(place));
        return;
      }
      goToGene(session.current, place, bloomTracks(place.assembly)).catch((err) => {
        console.error("[genome browser] going to a gene", err);
        setProblem(`${place.gene} could not be shown: ${reason(err)}`);
      });
    },
    [router],
  );
  const onOpenTogether = useCallback(
    async (assembly: string, places: GenePlace[]) => {
      setProblem(null);
      const link = picksLink(assembly, places.map((p) => p.gene));
      if (!session.current) {
        router.push(link);
        return;
      }
      try {
        await openPicks(session.current, assembly, places, bloomTracks(assembly));
        window.history.replaceState(null, "", withShownDatasets(link, window.location.search));
      } catch (err) {
        console.error("[genome browser] opening picks", err);
        setProblem(`The picked genes could not be opened: ${reason(err)}`);
      }
    },
    [router],
  );

  const onChooseGenome = useCallback(
    async (assembly: string) => {
      setProblem(null);
      const s = session.current;
      if (!s) return;
      try {
        const views = viewsForGenome(loaded, assembly, await contigLengths(s, assembly));
        if (!views) throw new Error("its chromosomes could not be read.");
        replaceViews(s, assembly, views);
        setDefaultGenome(null);
        // The clicked gene was in the replaced genome; another version has its own datasets.
        s.clearSelection?.();
        setSelected(null);
        setDatasetIds([]);
        window.history.replaceState(null, "", genomeLink(assembly, views[views.length - 1].loc));
      } catch (err) {
        console.error("[genome browser] choosing a genome", err);
        setProblem(`${assembly} could not be opened: ${reason(err)}`);
      }
    },
    [loaded],
  );

  const hasBloom = loaded.bloomGenomes.length > 0;
  return (
    <>
      {/* One toolbar line, then the clicked gene as a strip, then the browser. */}
      <div className="flex flex-wrap items-center gap-3 px-4">
        <GenomePicker
          choices={choices}
          value={openGenomes.length === 1 ? openGenomes[0] : ""}
          disabled={!ready}
          onChoose={onChooseGenome}
        />
        {hasBloom && (
          <GenomeGeneSearch
            bloomBuilds={loaded.bloomBuilds}
            openGenomes={searchedGenomes(openGenomes, defaultGenome)}
            onGoTo={onGoTo}
            onOpenTogether={onOpenTogether}
          />
        )}
      </div>
      {problem && <p className="px-4 text-sm text-red-700">{problem}</p>}
      {hasBloom && (
        <div
          ref={panelRef}
          tabIndex={0}
          role="region"
          aria-label="Clicked gene"
          className="mx-4 max-h-[20rem] overflow-y-auto"
          style={heldHeight === null ? undefined : { minHeight: heldHeight }}
        >
          <GenomeGenePanel
            selected={selected}
            bloomBuilds={loaded.bloomBuilds}
            datasetIds={datasetIds}
            onDatasetsChange={onDatasetsChange}
            onBusyChange={onPanelBusy}
          />
        </div>
      )}
      <JBrowseClient
        loaded={loaded}
        picks={picks}
        onSession={onSession}
        onChange={refresh}
        onDefaultOpened={setDefaultGenome}
        onSelect={onSelect}
      />
    </>
  );
}
