"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { genomeLabel } from "@/lib/jbrowse/bloom-genomes";
import { groupByGenome, searchScope } from "@/lib/jbrowse/browser-session";
import { searchGenes, type GenePlace } from "@/lib/jbrowse/gene-links";
import { MAX_PICKS } from "@/lib/jbrowse/several-genes";
import { createClientSupabaseClient } from "@/lib/supabase/client";

/** Most matches listed at once, shared between the genomes searched. */
const MAX_MATCHES = 100;
/** Pause after typing before searching, in ms. */
const TYPING_PAUSE_MS = 300;

interface Props {
  /** Each Bloom genome version's browser build, by assembly name. */
  bloomBuilds: Record<string, number>;
  /** The genomes open in the browser's views. */
  openGenomes: string[];
  /** Moves the browser to one gene. */
  onGoTo: (place: GenePlace) => void;
  /** Opens several genes of one genome together. */
  onOpenTogether: (assembly: string, genes: GenePlace[]) => Promise<void>;
}

const same = (a: GenePlace, b: GenePlace) => a.assembly === b.assembly && a.gene === b.gene;

/** Finds genes in Bloom's genomes by part of an ID or name: in the genomes open in the browser,
 * or all of them when none is; picks several from one genome to open together. */
export function GenomeGeneSearch({ bloomBuilds, openGenomes, onGoTo, onOpenTogether }: Props) {
  const [text, setText] = useState("");
  const [matches, setMatches] = useState<GenePlace[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [picks, setPicks] = useState<GenePlace[]>([]);
  const [opening, setOpening] = useState(false);
  // The results drop down over the page; closed by Escape, a click or focus elsewhere, going to a
  // gene, or opening the picks.
  const [open, setOpen] = useState(true);
  const root = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const away = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    // Capture: JBrowse stops mousedown on its ruler and overview before it reaches the document.
    document.addEventListener("mousedown", away, true);
    return () => document.removeEventListener("mousedown", away, true);
  }, []);

  const picked = picks[0] ?? null;
  const scope = useMemo(
    () => searchScope(openGenomes, picked?.assembly ?? null, bloomBuilds),
    [openGenomes, picked?.assembly, bloomBuilds],
  );
  const scopeKey = scope.join(",");
  const perGenome = Math.ceil(MAX_MATCHES / Math.max(1, scope.length));
  const searchedGenomes = openGenomes.filter((a) => bloomBuilds[a] !== undefined).map(genomeLabel);
  const searchedText = picked
    ? picked.label
    : searchedGenomes.length
      ? searchedGenomes.join(", ")
      : "Bloom's genomes";

  useEffect(() => {
    const term = text.trim();
    if (term.length < 2) {
      setMatches(null);
      return;
    }
    let live = true;
    const timer = setTimeout(() => {
      setFailed(false);
      searchGenes(createClientSupabaseClient(), term, perGenome, scope)
        .then((found) => {
          if (!live) return;
          setFailed(false);
          setMatches(found);
        })
        .catch((err) => {
          console.error("[gene search]", err);
          if (live) setFailed(true);
        });
    }, TYPING_PAUSE_MS);
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // scopeKey stands for scope's contents.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, scopeKey]);

  const isPicked = (p: GenePlace) => picks.some((q) => same(p, q));
  const toggle = (p: GenePlace) => setPicks((now) => (now.some((q) => same(p, q)) ? now.filter((q) => !same(p, q)) : [...now, p]));
  const full = picks.length >= MAX_PICKS;
  const shown = (matches ?? []).filter((m) => !picked || m.assembly === picked.assembly);
  const groups = groupByGenome(shown);
  const openTogether = () => {
    setOpening(true);
    setOpen(false);
    onOpenTogether(picks[0].assembly, picks).finally(() => setOpening(false));
  };

  return (
    <div
      ref={root}
      className="relative flex flex-wrap items-center gap-x-3 gap-y-1 text-sm"
      onKeyDown={(e) => {
        if (e.key === "ArrowDown" && e.target === input.current) {
          setOpen(true);
          return;
        }
        if (e.key !== "Escape") return;
        e.preventDefault(); // Chrome and Safari would also clear the search box
        setOpen(false);
        input.current?.focus();
      }}
      onBlur={(e) => {
        // Only focus landing outside closes it: Safari doesn't focus a clicked button or checkbox,
        // so a click inside blurs with no target, and clicks outside are caught on mousedown.
        if (e.relatedTarget && !root.current?.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <input
        ref={input}
        type="search"
        value={text}
        onChange={(e) => (setText(e.target.value), setOpen(true))}
        onClick={() => setOpen(true)}
        placeholder="Find a gene by ID or name, e.g. AT1G01010"
        aria-label="Find a gene in Bloom's genomes"
        className="w-80 rounded border border-stone-300 px-2 py-1"
      />
      {picked ? (
        <span className="text-stone-500">Picking from {picked.label}, one genome at a time.</span>
      ) : (
        searchedGenomes.length > 0 && <span className="text-stone-500">Searching {searchedText}.</span>
      )}
      {picks.length > 0 && (
        <span className="flex items-center gap-2">
          <span className="text-stone-700" title={picks.map((p) => p.gene).join(", ")}>
            {picks.length} picked
          </span>
          <button
            type="button"
            onClick={openTogether}
            disabled={opening}
            className="rounded bg-lime-700 px-2 py-0.5 text-white hover:bg-lime-800 disabled:opacity-60"
          >
            {opening ? "Opening…" : "Open together"}
          </button>
          <button type="button" onClick={() => setPicks([])} className="text-lime-700 hover:underline">
            Clear
          </button>
        </span>
      )}
      {full && <span className="text-stone-500">At most {MAX_PICKS} genes can be opened together.</span>}
      {failed && <span className="text-red-700">Genes could not be searched.</span>}
      {/* z-30 puts it over the page; JBrowse's own layers stay under it as its box is `isolate`. */}
      {open && matches && !failed && (
        <div
          role="group"
          aria-label="Genes found"
          // Focusable (not by Tab) so Safari, which doesn't focus a clicked checkbox or button, puts
          // focus here instead of on the page, and Escape still reaches the search.
          tabIndex={-1}
          className="absolute left-0 top-full z-30 mt-1 max-h-80 w-[40rem] max-w-[calc(100vw-2rem)] overflow-y-auto rounded border border-stone-200 bg-white p-2 shadow-lg outline-none"
        >
          {shown.length === 0 && <p className="text-stone-500">No gene in {searchedText} matches.</p>}
          {groups.map((group) => (
            <div key={group.assembly}>
              <p className="mt-1 font-medium text-stone-700">{group.label}</p>
              <ul>
                {group.places.map((m) => (
                  <li key={`${m.assembly} ${m.gene}`} className="flex items-center gap-2 whitespace-nowrap">
                    <input
                      type="checkbox"
                      checked={isPicked(m)}
                      disabled={full && !isPicked(m)}
                      onChange={() => toggle(m)}
                      aria-label={`Pick ${m.gene} in ${m.label}`}
                    />
                    <button
                      type="button"
                      onClick={() => (setOpen(false), onGoTo(m))}
                      className="text-lime-700 hover:underline"
                    >
                      {m.gene}
                    </button>
                    <span className="truncate text-stone-500">
                      {m.name && m.name !== m.gene ? `${m.name}, ` : ""}
                      {m.contig}:{m.start.toLocaleString()}..{m.end.toLocaleString()}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {groups.some((g) => g.places.length >= perGenome) && (
            <p className="text-stone-500">Showing the first {perGenome} per genome; type more to narrow it down.</p>
          )}
        </div>
      )}
    </div>
  );
}
