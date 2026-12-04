// @vitest-environment jsdom
/** The browser page's client side: the gene search moves JBrowse's own views, opens picks without
 * reloading the browser, and says when it could not. */

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { LoadedBrowserConfig } from "@/lib/jbrowse/bloom-genomes";
import type { BrowserSession } from "@/lib/jbrowse/browser-session";
import type { GenePlace } from "@/lib/jbrowse/gene-links";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const goToGene = vi.fn();
const openPicks = vi.fn();
vi.mock("@/lib/jbrowse/browser-session", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/jbrowse/browser-session")>()),
  goToGene: (...args: unknown[]) => goToGene(...args),
  openPicks: (...args: unknown[]) => openPicks(...args),
}));

type BrowserProps = {
  onSession: (s: BrowserSession) => void;
  onChange: () => void;
  onDefaultOpened: (a: string) => void;
  onSelect: () => void;
};
let browser: BrowserProps;
vi.mock("@/components/jbrowse-client", () => ({
  default: (props: BrowserProps) => {
    browser = props;
    return <div data-testid="jbrowse" />;
  },
}));

type SearchProps = {
  openGenomes: string[];
  onGoTo: (p: GenePlace) => void;
  onOpenTogether: (a: string, p: GenePlace[]) => Promise<void>;
};
let search: SearchProps | undefined;
type PickerProps = { value: string; disabled?: boolean; onChoose: (name: string) => void; choices: unknown };
let picker: PickerProps | undefined;
type PanelProps = {
  selected: { assembly: string; gene: string } | null;
  datasetIds: number[];
  onDatasetsChange: (ids: number[]) => void;
  onBusyChange: (busy: boolean) => void;
};
let panel: PanelProps | undefined;
vi.mock("@/components/genome-gene-panel", () => ({
  GenomeGenePanel: (props: PanelProps) => {
    panel = props;
    return <div data-testid="gene-panel" />;
  },
}));
vi.mock("@/components/genome-picker", () => ({
  GenomePicker: (props: PickerProps) => {
    picker = props;
    return <div data-testid="genome-picker" />;
  },
}));
vi.mock("@/components/genome-gene-search", () => ({
  GenomeGeneSearch: (props: SearchProps) => {
    search = props;
    return <div data-testid="gene-search" />;
  },
}));

import { GenomeBrowserView } from "./genome-browser-view";

const loaded = {
  config: { assemblies: [] },
  bloomGenomes: ["a.v1"],
  bloomBuilds: { "a.v1": 4 },
  error: null,
} as unknown as LoadedBrowserConfig;
const gene: GenePlace = { gene: "G1", name: null, assembly: "a.v1", label: "a v1", contig: "Chr1", start: 10, end: 90 };
const TRACKS = ["a.v1-genes"];
const session = (assemblies: string[]): BrowserSession => ({
  views: assemblies.map((a) => ({ type: "LinearGenomeView", assemblyNames: [a] })),
});

beforeEach(() => {
  vi.clearAllMocks();
  goToGene.mockResolvedValue(undefined);
  openPicks.mockResolvedValue(undefined);
  vi.spyOn(console, "error").mockImplementation(() => {});
  render(<GenomeBrowserView loaded={loaded} picks={null} />);
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("GenomeBrowserView", () => {
  it("offers no gene search or gene panel when Bloom holds no browsable genome", () => {
    cleanup();
    search = undefined;
    panel = undefined;
    render(<GenomeBrowserView loaded={{ ...loaded, bloomGenomes: [], bloomBuilds: {} }} picks={null} />);
    expect(search).toBeUndefined();
    expect(panel).toBeUndefined();
    expect(screen.queryByRole("region", { name: "Clicked gene" })).toBeNull();
  });

  it("holds the strip at its settled height while the panel reads, then lets it follow its content", () => {
    let resized = () => {};
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          resized = callback;
        }
        observe() {}
        disconnect() {}
      },
    );
    let height = 300;
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(() => height);
    cleanup();
    render(<GenomeBrowserView loaded={loaded} picks={null} />);
    const strip = screen.getByRole("region", { name: "Clicked gene" });

    resized(); // settled at 300
    act(() => panel!.onBusyChange(true));
    expect(strip.style.minHeight).toBe("300px");
    height = 120;
    resized(); // shrinks while busy: not taken as settled
    act(() => panel!.onBusyChange(false));
    expect(strip.style.minHeight).toBe("");
    act(() => panel!.onBusyChange(true));
    expect(strip.style.minHeight).toBe("300px");
  });

  it("puts the genome and search on one line, then the clicked gene, then the browser", () => {
    const toolbar = screen.getByTestId("gene-search").parentElement!;
    expect(toolbar.contains(screen.getByTestId("genome-picker"))).toBe(true);
    const strip = screen.getByRole("region", { name: "Clicked gene" });
    expect(strip.contains(screen.getByTestId("gene-panel"))).toBe(true);
    expect(strip.className).toMatch(/overflow-y-auto/);
    const after = (a: Element, b: Element) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    expect(after(toolbar, strip)).toBe(true);
    expect(after(strip, screen.getByTestId("jbrowse"))).toBe(true);
  });

  it("searches the genomes open in JBrowse, kept up as its views change", () => {
    const s = session(["a.v1"]);
    act(() => browser.onSession(s));
    expect(search!.openGenomes).toEqual(["a.v1"]);
    s.views.push({ type: "LinearGenomeView", assemblyNames: ["b.v2"] });
    act(() => browser.onChange());
    expect(search!.openGenomes).toEqual(["a.v1", "b.v2"]);
  });

  it("opens a gene's link before JBrowse has a session", () => {
    act(() => search!.onGoTo(gene));
    expect(push).toHaveBeenCalledWith("/app/jbrowse?genome=a.v1&loc=Chr1%3A10..90");
    expect(goToGene).not.toHaveBeenCalled();
  });

  it("moves JBrowse to a gene, with the genome's tracks for a new view", () => {
    const s = session(["a.v1"]);
    act(() => browser.onSession(s));
    act(() => search!.onGoTo(gene));
    expect(goToGene).toHaveBeenCalledWith(s, gene, TRACKS);
    expect(push).not.toHaveBeenCalled();
  });

  it("says when a gene could not be shown", async () => {
    goToGene.mockRejectedValue(new Error("no such contig"));
    act(() => browser.onSession(session([])));
    act(() => search!.onGoTo(gene));
    expect(await screen.findByText("G1 could not be shown: no such contig")).toBeTruthy();
  });

  it("opens picks in JBrowse's views without reloading it, and keeps the link", async () => {
    const replace = vi.spyOn(window.history, "replaceState");
    const s = session(["a.v1", "b.v2"]);
    act(() => browser.onSession(s));
    await act(() => search!.onOpenTogether("a.v1", [gene]));
    expect(openPicks).toHaveBeenCalledWith(s, "a.v1", [gene], TRACKS);
    expect(replace).toHaveBeenCalledWith(null, "", "/app/jbrowse?genome=a.v1&genes=G1");
    expect(push).not.toHaveBeenCalled();
  });

  it("says when picks could not be opened", async () => {
    openPicks.mockRejectedValue(new Error("Assembly not found"));
    act(() => browser.onSession(session([])));
    await act(() => search!.onOpenTogether("a.v1", [gene]));
    expect(screen.getByText("The picked genes could not be opened: Assembly not found")).toBeTruthy();
  });

  it("opens the picks' link before JBrowse has a session", async () => {
    await act(() => search!.onOpenTogether("a.v1", [gene]));
    expect(push).toHaveBeenCalledWith("/app/jbrowse?genome=a.v1&genes=G1");
  });

  it("clears an earlier problem on the next action", async () => {
    goToGene.mockRejectedValueOnce(new Error("x"));
    act(() => browser.onSession(session([])));
    act(() => search!.onGoTo(gene));
    await screen.findByText("G1 could not be shown: x");
    act(() => search!.onGoTo(gene));
    expect(screen.queryByText("G1 could not be shown: x")).toBeNull();
  });

  it("searches every genome while only the default view is open, then the open ones", () => {
    act(() => {
      browser.onDefaultOpened("a.v1");
      browser.onSession(session(["a.v1"]));
    });
    expect(search?.openGenomes).toEqual([]);
    const both = session(["a.v1", "b.v2"]);
    act(() => browser.onSession(both));
    expect(search?.openGenomes).toEqual(["a.v1", "b.v2"]);
  });

  describe("the genome selector", () => {
    const REGIONS = { regions: [{ refName: "Chr1", start: 0, end: 30_427_671 }] };
    const choosing = (regions: unknown = REGIONS) => {
      const old = { type: "LinearGenomeView", assemblyNames: ["b.v2"] };
      const s = {
        views: [old],
        addView: vi.fn(),
        removeView: vi.fn(),
        assemblyManager: { waitForAssembly: vi.fn(async () => regions) },
      } as unknown as BrowserSession & { addView: ReturnType<typeof vi.fn>; removeView: ReturnType<typeof vi.fn> };
      act(() => browser.onSession(s));
      return { s, old };
    };

    it("is off until JBrowse is ready, then follows the one open genome", () => {
      expect(picker?.disabled).toBe(true);
      act(() => browser.onSession(session(["a.v1"])));
      expect(picker?.disabled).toBe(false);
      expect(picker?.value).toBe("a.v1");
      act(() => browser.onSession(session(["a.v1", "b.v2"])));
      expect(picker?.value).toBe("");
    });

    it("replaces the views with a chosen Bloom genome's views, narrows the search and records the address", async () => {
      vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
      act(() => browser.onDefaultOpened("a.v1"));
      const { s, old } = choosing();
      await act(async () => picker!.onChoose("a.v1"));
      expect(s.removeView).toHaveBeenCalledWith(old);
      expect(s.addView.mock.calls).toEqual([
        ["LinearGenomeView", { init: { assembly: "a.v1", loc: "Chr1:1..30427671", tracks: ["a.v1-gene-density"] } }],
        ["LinearGenomeView", { init: { assembly: "a.v1", loc: "Chr1:1..50000", tracks: ["a.v1-sequence", "a.v1-genes"] } }],
      ]);
      expect(window.history.replaceState).toHaveBeenCalledWith(null, "", "/app/jbrowse?genome=a.v1&loc=Chr1%3A1..50000");
      act(() => browser.onSession({ views: [{ type: "LinearGenomeView", assemblyNames: ["a.v1"] }] }));
      expect(search?.openGenomes).toEqual(["a.v1"]);
    });

    it("names a chosen genome whose chromosomes cannot be read, keeping the views", async () => {
      const { s } = choosing({ regions: [] });
      await act(async () => picker!.onChoose("a.v1"));
      expect(screen.getByText("a.v1 could not be opened: its chromosomes could not be read.")).toBeTruthy();
      expect(s.removeView).not.toHaveBeenCalled();
      expect(s.addView).not.toHaveBeenCalled();
    });

    it("drops the gene clicked in the replaced genome and the datasets named before, in the panel and the address", async () => {
      const replace = vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
      const s = {
        views: [{ id: "v", type: "LinearGenomeView", assemblyNames: ["a.v1"] }],
        selection: { get: (key: string) => (key === "gene_id" ? "G1" : undefined) },
        clearSelection: vi.fn(),
        addView: vi.fn(),
        removeView: vi.fn(),
        assemblyManager: { waitForAssembly: vi.fn(async () => REGIONS) },
      };
      act(() => browser.onSession(s as unknown as BrowserSession));
      act(() => browser.onSelect());
      act(() => panel!.onDatasetsChange([15]));
      expect(panel?.selected).toEqual({ assembly: "a.v1", gene: "G1" });

      await act(async () => picker!.onChoose("a.v1"));
      expect(s.clearSelection).toHaveBeenCalled();
      expect(panel?.selected).toBeNull();
      expect(panel?.datasetIds).toEqual([]);
      expect(replace).toHaveBeenLastCalledWith(null, "", "/app/jbrowse?genome=a.v1&loc=Chr1%3A1..50000");
    });
  });

  describe("gene panel", () => {
    const at = (href: string) => {
      cleanup();
      window.history.replaceState(null, "", href);
      render(<GenomeBrowserView loaded={loaded} picks={null} />);
    };
    afterEach(() => window.history.replaceState(null, "", "/"));

    const clicked = (gene_id: unknown) => ({
      views: [{ id: "v", type: "LinearGenomeView", assemblyNames: ["a.v1"] }],
      selection: { get: (key: string) => (key === "gene_id" ? gene_id : undefined) },
    });

    it("is given the gene clicked in JBrowse, and nothing once the selection clears", () => {
      const s = clicked("G1");
      act(() => browser.onSession(s));
      expect(panel?.selected).toBeNull();
      act(() => browser.onSelect());
      expect(panel?.selected).toEqual({ assembly: "a.v1", gene: "G1" });
      act(() => {
        (s as { selection?: unknown }).selection = undefined;
        browser.onSelect();
      });
      expect(panel?.selected).toBeNull();
    });

    it("scrolls back up to the panel when a gene is clicked with the panel scrolled past", () => {
      const scrollBy = vi.fn();
      vi.stubGlobal("scrollBy", scrollBy);
      const box = vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ top: -300 } as DOMRect);
      act(() => browser.onSession(clicked("G1")));
      act(() => browser.onSelect());
      expect(scrollBy).toHaveBeenCalledWith({ top: -316, behavior: "smooth" });
    });

    it("leaves the page where it is when the panel is in view, or the selection clears", () => {
      const scrollBy = vi.fn();
      vi.stubGlobal("scrollBy", scrollBy);
      const box = vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ top: 120 } as DOMRect);
      const s = clicked("G1");
      act(() => browser.onSession(s));
      act(() => browser.onSelect());
      box.mockReturnValue({ top: -300 } as DOMRect);
      act(() => {
        (s as { selection?: unknown }).selection = undefined;
        browser.onSelect();
      });
      expect(scrollBy).not.toHaveBeenCalled();
    });

    it("drops the gene once its genome's views are closed", () => {
      const s = clicked("G1");
      act(() => browser.onSession(s));
      act(() => browser.onSelect());
      act(() => browser.onChange()); // views unchanged
      expect(panel?.selected).toEqual({ assembly: "a.v1", gene: "G1" });
      act(() => {
        s.views = [{ id: "w", type: "LinearGenomeView", assemblyNames: ["b.v2"] }];
        browser.onChange();
      });
      expect(panel?.selected).toBeNull();
    });

    it("reads the datasets the address names, and records the picker's choice there", () => {
      at("/app/jbrowse?genome=a.v1&loc=Chr1%3A1..9&datasets=15,x,12");
      expect(panel?.datasetIds).toEqual([15, 12]);
      act(() => panel!.onDatasetsChange([16]));
      expect(panel?.datasetIds).toEqual([16]);
      expect(window.location.pathname + window.location.search).toBe("/app/jbrowse?genome=a.v1&loc=Chr1%3A1..9&datasets=16");
    });

    it("keeps the datasets when picks are opened in place", async () => {
      at("/app/jbrowse?genome=a.v1&datasets=15");
      act(() => browser.onSession(session(["a.v1"])));
      await act(() => search!.onOpenTogether("a.v1", [gene]));
      expect(window.location.pathname + window.location.search).toBe("/app/jbrowse?genome=a.v1&genes=G1&datasets=15");
    });
  });
});
