import { describe, expect, it } from "vitest";

import { panelScroll, selectedGene } from "./selected-gene";

const BUILDS = { "athaliana.col-0.hpiv02.v1": 7, "tair10.v1": 3 };
const LGV = "LinearGenomeView";

const feature = (attrs: Record<string, unknown>) => ({ get: (key: string) => attrs[key] });
const session = (
  selection: unknown,
  views: { id: string; type?: string; assemblyNames: string[] }[],
  focusedViewId?: string,
) => ({ selection, focusedViewId, views: views.map((v) => ({ type: LGV, ...v })) });

describe("selectedGene", () => {
  it("reads the clicked feature's gene_id in the only open genome", () => {
    const s = session(feature({ gene_id: "AT1G01010" }), [{ id: "a", assemblyNames: ["athaliana.col-0.hpiv02.v1"] }]);
    expect(selectedGene(s, BUILDS)).toEqual({ assembly: "athaliana.col-0.hpiv02.v1", gene: "AT1G01010" });
  });

  it("reads a gene_id given as a list, as GFF3 attributes can be, and trims it", () => {
    const s = session(feature({ gene_id: [" AT1G01010 "] }), [{ id: "a", assemblyNames: ["tair10.v1"] }]);
    expect(selectedGene(s, BUILDS)?.gene).toBe("AT1G01010");
  });

  it("uses the focused view's genome when several are open", () => {
    const views = [
      { id: "a", assemblyNames: ["athaliana.col-0.hpiv02.v1"] },
      { id: "b", assemblyNames: ["tair10.v1"] },
    ];
    expect(selectedGene(session(feature({ gene_id: "G" }), views, "b"), BUILDS)?.assembly).toBe("tair10.v1");
    expect(selectedGene(session(feature({ gene_id: "G" }), views), BUILDS)).toBeNull();
  });

  it("gives nothing for a click in a view that is not linear, rather than the linear view's genome", () => {
    const views = [
      { id: "a", assemblyNames: ["tair10.v1"] },
      { id: "s", type: "LinearSyntenyView", assemblyNames: ["tair10.v1", "athaliana.col-0.hpiv02.v1"] },
    ];
    expect(selectedGene(session(feature({ gene_id: "G" }), views, "s"), BUILDS)).toBeNull();
    expect(selectedGene(session(feature({ gene_id: "G" }), views, "a"), BUILDS)?.assembly).toBe("tair10.v1");
  });

  it("treats two views of one genome as one genome", () => {
    const views = [
      { id: "a", assemblyNames: ["tair10.v1"] },
      { id: "b", assemblyNames: ["tair10.v1"] },
    ];
    expect(selectedGene(session(feature({ gene_id: "G" }), views), BUILDS)?.assembly).toBe("tair10.v1");
  });

  it("gives nothing for an outside assembly, a feature without a gene, or no selection", () => {
    const outside = [{ id: "a", assemblyNames: ["Sbicolor_454"] }];
    expect(selectedGene(session(feature({ gene_id: "G" }), outside), BUILDS)).toBeNull();
    const bloom = [{ id: "a", assemblyNames: ["tair10.v1"] }];
    expect(selectedGene(session(feature({ name: "G" }), bloom), BUILDS)).toBeNull();
    expect(selectedGene(session(feature({ gene_id: "  " }), bloom), BUILDS)).toBeNull();
    expect(selectedGene(session(undefined, bloom), BUILDS)).toBeNull();
    expect(selectedGene(session({ trackId: "x" }, bloom), BUILDS)).toBeNull();
    expect(selectedGene(null, BUILDS)).toBeNull();
  });
});

describe("panelScroll", () => {
  it("scrolls a panel below the screen's middle up to it", () => {
    expect(panelScroll(900, 800)).toBe(500);
  });

  it("leaves a panel already in the screen's top half where it is", () => {
    expect(panelScroll(400, 800)).toBe(0);
    expect(panelScroll(-50, 800)).toBe(0);
  });
});
