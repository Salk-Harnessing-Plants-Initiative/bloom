// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";

const db = vi.hoisted(() => ({
  rows: {} as Record<string, unknown>,
  errors: {} as Record<string, unknown>,
  calls: [] as { table: string; select: string; filters: Record<string, unknown> }[],
}));

vi.mock("@/lib/supabase/server", () => ({
  createServerSupabaseClient: async () => ({
    from: (table: string) => {
      const filters: Record<string, unknown> = {};
      const call = { table, select: "", filters };
      db.calls.push(call);
      const result = { data: db.rows[table] ?? null, error: db.errors[table] ?? null };
      const query: Record<string, unknown> = {
        single: async () => result,
        maybeSingle: async () => result,
        then: (ok: (r: typeof result) => unknown) => Promise.resolve(result).then(ok),
      };
      query.select = (columns: string) => {
        call.select = columns;
        return query;
      };
      for (const m of ["order", "limit"]) query[m] = () => query;
      for (const m of ["eq", "is"])
        query[m] = (column: string, value: unknown) => {
          filters[column] = value;
          return query;
        };
      return query;
    },
  }),
  getUser: async () => null,
}));
vi.mock("mixpanel", () => ({ default: { init: vi.fn() } }));
vi.mock("@/components/recent-phenotypes-by-plate-scanner/PlateVideo", () => ({
  PlateVideo: (p: { availableFrames: number }) => <div data-testid="video">{p.availableFrames}</div>,
}));
vi.mock("@/components/recent-phenotypes-by-plate-scanner/PlateTimeSeries", () => ({
  PlateTimeSeries: (p: { points: unknown[] }) => <div data-testid="series">{p.points.length}</div>,
}));
vi.mock("@/components/recent-phenotypes-by-plate-scanner/PlateSingleScans", () => ({
  PlateSingleScans: (p: { title: string; scans: { metadata: PlateMetadata | null }[] }) => (
    <div>
      <h2>{p.title}</h2>
      <div data-testid="singles">{p.scans.length}</div>
      <div data-testid="accessions">
        {p.scans.map((s) => s.metadata?.accession_name ?? "none").join()}
      </div>
    </div>
  ),
}));

import type { PlateMetadata } from "@/components/recent-phenotypes-by-plate-scanner/PlateSections";
import WavePlateDetail from "./page";

let id = 0;
const scan = (scan_mode: string, accession: string | null = null) => ({
  id: ++id,
  cycle_number: id,
  capture_date: `2026-05-01T00:00:${String(id).padStart(2, "0")}Z`,
  gravi_images: { object_path: `${id}.tif` },
  gravi_scan_sessions: { scan_mode },
  gravi_scan_metadata_accession: accession && {
    id: 1,
    plate_id: "Plate_1",
    accession_name: accession,
    wave_number: 1,
    custom_note: null,
    gravi_scan_metadata_sections: [
      { plate_section_id: "S1", medium: null, gravi_scan_metadata_section_plants: [{ plant_qr: "QR1" }] },
    ],
  },
});

async function open(scans: unknown[], video: unknown = null) {
  db.rows = {
    gravi_experiments: { id: 12, name: "exp", species: { id: 2, common_name: "rice" } },
    gravi_scans: scans,
    gravi_plate_videos: video,
  };
  render(
    await WavePlateDetail({
      params: Promise.resolve({ speciesId: "2", experimentId: "12", waveNumber: "1", plateId: "Plate_1" }),
    }),
  );
}
const headings = () => screen.getAllByRole("heading").map((h) => h.textContent);

beforeEach(() => {
  id = 0;
  db.calls = [];
  db.errors = {};
});
afterEach(cleanup);

describe("plate page", () => {
  it("shows one single scan and nothing about time", async () => {
    await open([scan("single", "Col-0")]);
    expect(headings()).toEqual(["Scan"]);
    expect(screen.getByText("1 scan · 1 section")).toBeTruthy();
    expect(screen.queryByTestId("series")).toBeNull();
    expect(screen.queryByTestId("video")).toBeNull();
  });

  it("shows repeat single scans as scans, not time points", async () => {
    await open([scan("single"), scan("single"), scan("single")]);
    expect(headings()).toEqual(["Single scans"]);
    expect(screen.getByText(/^3 scans/)).toBeTruthy();
  });

  it("keeps time points on top and the time-lapse last for a continuous run", async () => {
    await open([scan("continuous", "Col-0"), scan("continuous", "Col-0")]);
    expect(headings()).toEqual(["Time points", "Sections", "Growth time-lapse"]);
    expect(screen.queryByTestId("singles")).toBeNull();
  });

  it("keeps single scans out of the time points, and counts every capture for the video", async () => {
    await open([scan("continuous"), scan("continuous"), scan("single")]);
    expect(screen.getByTestId("series").textContent).toBe("2");
    expect(screen.getByTestId("singles").textContent).toBe("1");
    expect(screen.getByTestId("video").textContent).toBe("3");
  });

  it("still shows a stored video on a plate with only single scans", async () => {
    await open([scan("single")], { object_path: "v.mp4", generated_at: null, frame_count: 1 });
    expect(headings()).toEqual(["Scan", "Growth time-lapse"]);
  });

  it("gives each single scan its own metadata", async () => {
    await open([scan("single", "Col-0"), scan("single"), scan("single", "Ler")]);
    expect(screen.getByTestId("accessions").textContent).toBe("Col-0,none,Ler");
    expect(screen.getByText(/Accession Ler/)).toBeTruthy();
  });

  it("asks for each scan's mode, image and metadata", async () => {
    await open([scan("single")]);
    const { select } = db.calls.find((c) => c.table === "gravi_scans")!;
    for (const part of [
      "capture_date",
      "cycle_number",
      "gravi_images(object_path)",
      "gravi_scan_sessions(scan_mode)",
      "gravi_scan_metadata_accession(id, ",
      "accession_name",
      "custom_note",
      "gravi_scan_metadata_sections(plate_section_id, medium, gravi_scan_metadata_section_plants(plant_qr))",
    ])
      expect(select).toContain(part);
  });

  it("says when the scans could not be loaded, instead of that there are none", async () => {
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    db.errors = { gravi_scans: { message: "down" } };
    await open([]);
    expect(screen.getByRole("alert").textContent).toMatch(/Could not load/);
    expect(screen.queryByText(/No scans captured yet/)).toBeNull();
    log.mockRestore();
  });

  it("says there are no scans when the plate has none", async () => {
    await open([]);
    expect(screen.getByText("No scans captured yet.")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("reads metadata only through this experiment's scans", async () => {
    await open([scan("single", "Col-0"), scan("single")]);
    expect(screen.getByText(/Accession Col-0/)).toBeTruthy();
    expect(db.calls.map((c) => c.table)).not.toContain("gravi_scan_metadata_accession");
    expect(db.calls.find((c) => c.table === "gravi_scans")?.filters).toEqual({
      experiment_id: 12,
      plate_id: "Plate_1",
      wave_number: 1,
    });
  });
});
