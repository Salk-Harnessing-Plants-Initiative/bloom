// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";

const db = vi.hoisted(() => ({ row: null as unknown, table: "", select: "" }));

vi.mock("@/lib/supabase/server", () => ({
  createServerSupabaseClient: async () => ({
    from: (table: string) => ({
      select: (columns: string) => {
        db.table = table;
        db.select = columns;
        return { eq: () => ({ single: async () => ({ data: db.row, error: null }) }) };
      },
    }),
  }),
  getUser: async () => null,
}));
vi.mock("mixpanel", () => ({ default: { init: vi.fn() } }));
vi.mock("@/components/recent-phenotypes-by-plate-scanner/PlateImage", () => ({
  PlateImage: () => null,
}));

import PlateExperiment from "./page";

let id = 0;
const scan = (plate_id: string, scan_mode: string, wave_number: number | null, time: string) => ({
  id: ++id,
  plate_id,
  plate_index: null,
  wave_number,
  cycle_number: id,
  capture_date: time,
  gravi_images: null,
  gravi_scan_sessions: { scan_mode },
  gravi_scan_metadata_accession: null,
});

async function open(gravi_scans: unknown[]) {
  db.row = {
    id: 12,
    name: "my-exp",
    system_name: null,
    species: { id: 2, common_name: "rice" },
    cyl_scientists: null,
    accessions: null,
    gravi_scans,
  };
  render(
    await PlateExperiment({ params: Promise.resolve({ speciesId: "2", experimentId: "12" }) }),
  );
}
afterEach(cleanup);

describe("experiment page", () => {
  it("lists each wave with its mode, dates and counts", async () => {
    await open([
      scan("P1", "single", 1, "2026-05-05T16:00:00Z"),
      scan("P2", "single", 1, "2026-05-05T19:00:00Z"),
      scan("P1", "continuous", 2, "2026-05-08T16:00:00Z"),
      scan("P1", "continuous", 2, "2026-05-09T16:00:00Z"),
    ]);
    expect(screen.getByText("Single scans")).toBeTruthy();
    // One day of scanning is one date, not "May 5 – May 5, 2026".
    expect(screen.getByText("Scanned May 5, 2026 · 2 plates")).toBeTruthy();
    expect(screen.getByText("Time series")).toBeTruthy();
    expect(
      screen.getByText("Scanned May 8 – May 9, 2026 · 1 plate · 2 time points"),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Wave 2" }).getAttribute("href")).toBe(
      "/app/plate-phenotypes/2/12/wave/2",
    );
  });

  it("treats one evening at Salk as one day, though it spans two in UTC", async () => {
    await open([
      scan("P1", "single", 1, "2026-05-05T23:00:00Z"),
      scan("P2", "single", 1, "2026-05-06T02:00:00Z"),
    ]);
    expect(screen.getByText("Scanned May 5, 2026 · 2 plates")).toBeTruthy();
  });

  it("goes straight to the plates when no scan has a wave", async () => {
    await open([scan("P1", "single", null, "2026-05-05T16:00:00Z")]);
    expect(screen.queryByText(/Select a wave/)).toBeNull();
    expect(screen.getByRole("link", { name: "P1" }).getAttribute("href")).toBe(
      "/app/plate-phenotypes/2/12/wave/none/P1",
    );
  });

  it("says when there are no scans", async () => {
    await open([]);
    expect(screen.getByText("No plate scans uploaded yet.")).toBeTruthy();
  });

  it("asks for each scan's mode, image and metadata", async () => {
    await open([]);
    expect(db.table).toBe("gravi_experiments");
    for (const part of [
      "gravi_scans(id, plate_id, plate_index, wave_number, cycle_number, capture_date, ",
      "gravi_images(object_path)",
      "gravi_scan_sessions(scan_mode)",
      "gravi_scan_metadata_accession(plate_id, accession_name, ",
      "gravi_scan_metadata_sections(plate_section_id, medium, gravi_scan_metadata_section_plants(plant_qr))",
    ])
      expect(db.select).toContain(part);
  });
});
