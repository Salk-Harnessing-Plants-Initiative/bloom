// Pure grouping/sorting for the plate-phenotypes experiment page.
// Scans are grouped by (wave, plate) — not plate alone — so that plates which
// reuse the same plate_id across waves (the plate scanner restarts numbering
// each wave) do not collapse into one another.

export interface MetadataPlant {
  plant_qr: string;
}

export interface MetadataSection {
  plate_section_id: string;
  medium: string | null;
  gravi_scan_metadata_section_plants: MetadataPlant[];
}

export interface MetadataAccession {
  plate_id: string;
  accession_name: string;
  wave_number: number | null;
  gravi_scan_metadata_sections: MetadataSection[];
}

// What decides whether a scan is part of a time series.
export interface ModeScan {
  cycle_number: number | null;
  gravi_scan_sessions: { scan_mode: string } | null;
}

// What decides which plate, in which wave, a scan belongs to.
export interface PlateKeyScan {
  plate_id: string | null;
  wave_number: number | null;
}

export interface ScanRow extends ModeScan {
  id: number;
  plate_id: string | null;
  plate_index: string | null;
  wave_number: number | null;
  capture_date: string;
  gravi_images: { object_path: string } | null;
  gravi_scan_metadata_accession: MetadataAccession | null;
}

export interface ScansByMode<T> {
  series: T[];
  singles: T[];
}

export interface PlateGroup extends ScansByMode<ScanRow> {
  plate_id: string;
  latestScan: ScanRow;
  scans: ScanRow[];
  accessionName: string | null;
  waveNumber: number | null;
  sections: MetadataSection[];
}

export interface WaveGroup {
  waveNumber: number | null;
  plates: PlateGroup[];
}

// A scan's wave is its own wave_number, the column the plate page, the videos
// and bloomctl read; null means "no wave".
export function scanWave(scan: PlateKeyScan): number | null {
  return scan.wave_number ?? null;
}

// Splits one plate's scans into time-series captures and single scans. A scan
// can arrive without a session, so with no recorded mode several distinct
// cycles mean a time series. Order is kept.
export function splitByMode<T extends ModeScan>(scans: T[]): ScansByMode<T> {
  const unknownCycles = new Set(
    scans
      .filter((s) => !s.gravi_scan_sessions && s.cycle_number !== null)
      .map((s) => s.cycle_number),
  );
  const series: T[] = [];
  const singles: T[] = [];
  for (const scan of scans) {
    const inSeries = scan.gravi_scan_sessions
      ? scan.gravi_scan_sessions.scan_mode === "continuous"
      : unknownCycles.size > 1;
    (inSeries ? series : singles).push(scan);
  }
  return { series, singles };
}

// One list of scans per (wave, plate). Scans with no plate_id are dropped.
export function scansByPlate<T extends PlateKeyScan>(scans: T[]): T[][] {
  const byWavePlate = new Map<string, T[]>();
  for (const scan of scans) {
    if (!scan.plate_id) continue;
    const key = `${scanWave(scan) ?? ""} ${scan.plate_id}`;
    const list = byWavePlate.get(key) ?? [];
    list.push(scan);
    byWavePlate.set(key, list);
  }
  return [...byWavePlate.values()];
}

// A plate's metadata: from its newest scan that has any, since some scans are not linked to it.
export function latestMetadata<M>(
  scans: { capture_date: string; gravi_scan_metadata_accession: M | null }[],
): M | null {
  let newest: { date: string; metadata: M } | null = null;
  for (const { capture_date: date, gravi_scan_metadata_accession: metadata } of scans) {
    if (metadata && (!newest || date > newest.date)) newest = { date, metadata };
  }
  return newest?.metadata ?? null;
}

// The mode a set of plates holds, and its longest time series. Single scans never count as time points.
export function modeSummary(plates: ScansByMode<unknown>[]): {
  label: string | null;
  timepoints: number;
} {
  const label =
    [
      plates.some((p) => p.series.length > 0) ? "Time series" : null,
      plates.some((p) => p.singles.length > 0) ? "Single scans" : null,
    ]
      .filter(Boolean)
      .join(" + ") || null;
  const timepoints = Math.max(0, ...plates.map((p) => p.series.length));
  return { label, timepoints };
}

export function countOf(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

// Natural sort key: trailing integer so Plate_2 < Plate_10.
export function plateSortKey(plate_id: string): number {
  const match = plate_id.match(/(\d+)$/);
  return match ? parseInt(match[1], 10) : Number.POSITIVE_INFINITY;
}

function comparePlates(a: PlateGroup, b: PlateGroup): number {
  const an = plateSortKey(a.plate_id);
  const bn = plateSortKey(b.plate_id);
  if (an !== bn) return an - bn;
  return a.plate_id.localeCompare(b.plate_id);
}

// Waves ascending; "no wave" (null) sorts last.
function compareWaves(a: WaveGroup, b: WaveGroup): number {
  if (a.waveNumber === b.waveNumber) return 0;
  if (a.waveNumber === null) return 1;
  if (b.waveNumber === null) return -1;
  return a.waveNumber - b.waveNumber;
}

// Group scans into waves, each holding its own plates. Keyed by (wave, plate)
// so a plate_id reused across waves stays two distinct plates.
export function groupByWave(scans: ScanRow[]): WaveGroup[] {
  const plateGroups: PlateGroup[] = [];
  for (const list of scansByPlate(scans)) {
    list.sort((a, b) => b.capture_date.localeCompare(a.capture_date));
    const latest = list[0];
    const meta = latestMetadata(list);
    plateGroups.push({
      plate_id: latest.plate_id as string,
      latestScan: latest,
      scans: list,
      ...splitByMode(list),
      accessionName: meta?.accession_name ?? null,
      waveNumber: scanWave(latest),
      sections: meta?.gravi_scan_metadata_sections ?? [],
    });
  }

  const byWave = new Map<number | null, PlateGroup[]>();
  for (const group of plateGroups) {
    const arr = byWave.get(group.waveNumber) ?? [];
    arr.push(group);
    byWave.set(group.waveNumber, arr);
  }

  const waves: WaveGroup[] = [...byWave.entries()].map(([waveNumber, plates]) => ({
    waveNumber,
    plates: plates.sort(comparePlates),
  }));
  waves.sort(compareWaves);
  return waves;
}

export function waveLabel(waveNumber: number | null): string {
  return waveNumber === null ? "No wave" : `Wave ${waveNumber}`;
}

// URL-safe wave key (null → "none") and its inverse, for the wave route.
export function waveKey(waveNumber: number | null): string {
  return waveNumber === null ? "none" : String(waveNumber);
}

export function parseWaveKey(key: string): number | null {
  return key === "none" ? null : Number(key);
}

// Earliest/latest scan capture_date across a wave's plates (ISO strings, or
// null when the wave has no scans). capture_date is ISO, so string min/max
// is chronological.
export function waveScanDateRange(plates: PlateGroup[]): {
  first: string | null;
  last: string | null;
} {
  let first: string | null = null;
  let last: string | null = null;
  for (const plate of plates) {
    for (const scan of plate.scans) {
      const d = scan.capture_date;
      if (!d) continue;
      if (first === null || d < first) first = d;
      if (last === null || d > last) last = d;
    }
  }
  return { first, last };
}
