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

import PlateSpecies from "./page";

const scan = (plate_id: string, scan_mode: string, cycle_number = 1, wave_number = 1) => ({
  plate_id,
  wave_number,
  cycle_number,
  gravi_scan_sessions: { scan_mode },
});
const session = (id: number, scan_mode: string, day: number, seconds: number | null) => ({
  id,
  scan_mode,
  started_at: `2026-05-0${day}T18:00:00Z`,
  total_cycles: null,
  duration_seconds: seconds,
  actual_duration_seconds: null,
  phenotypers: null,
});

async function open(experiments: { gravi_scans: unknown[]; gravi_scan_sessions: unknown[] }[]) {
  db.row = {
    id: 2,
    common_name: "rice",
    gravi_experiments: experiments.map((e, i) => ({
      id: 12 + i,
      name: `exp-${i}`,
      system_name: null,
      cyl_scientists: null,
      accessions: null,
      ...e,
    })),
  };
  render(await PlateSpecies({ params: Promise.resolve({ speciesId: "2" }) }));
}
afterEach(cleanup);

describe("species page", () => {
  it("counts a plate scanned twice as one plate, with no time points for single scans", async () => {
    await open([
      {
        gravi_scans: [scan("P1", "single"), scan("P1", "single", 2), scan("P2", "single")],
        gravi_scan_sessions: [session(1, "single", 1, 40)],
      },
    ]);
    expect(screen.getByText("Single scans")).toBeTruthy();
    expect(screen.getByText("Scanned May 1, 2026 · 2 plates")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Exp 0" }).getAttribute("href")).toBe(
      "/app/plate-phenotypes/2/12",
    );
  });

  it("takes the duration from the continuous run, not from a later single scan", async () => {
    await open([
      {
        gravi_scans: [scan("P1", "continuous", 1), scan("P1", "continuous", 2), scan("P2", "single")],
        gravi_scan_sessions: [session(1, "continuous", 1, 7200), session(2, "single", 3, 40)],
      },
    ]);
    expect(screen.getByText("Time series + Single scans")).toBeTruthy();
    expect(
      screen.getByText(
        "Scanned May 3, 2026 · 2 time points collected over 2h · 2 plates · 2 sessions",
      ),
    ).toBeTruthy();
  });

  it("says when the species has no plate experiments", async () => {
    await open([]);
    expect(screen.getByText("No plate experiments found for this species.")).toBeTruthy();
  });

  it("asks for each scan's plate, wave, cycle and mode", async () => {
    await open([]);
    expect(db.table).toBe("species");
    expect(db.select).toContain(
      "gravi_scans(plate_id, wave_number, cycle_number, gravi_scan_sessions(scan_mode))",
    );
    expect(db.select).toContain("gravi_scan_sessions(id, scan_mode, started_at,");
  });
});
