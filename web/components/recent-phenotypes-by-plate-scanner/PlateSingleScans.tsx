"use client";

import { useMemo, useState } from "react";
import { PlateImage } from "./PlateImage";
import {
  PlateSections,
  SectionHeading,
  type PlateMetadata,
} from "./PlateSections";
import type { TimePoint } from "./PlateTimeSeries";
import { formatScannerTime } from "./plate-times";

export interface SingleScan extends TimePoint {
  metadata: PlateMetadata | null;
}

/**
 * Single scans of one plate: the latest shown large, the rest one click away,
 * beside what is planted on the scan shown.
 */
export function PlateSingleScans({
  title,
  scans,
  plateMetadata,
}: {
  title: string;
  scans: SingleScan[];
  // What the page header shows; stands in for a scan with no metadata of its own.
  plateMetadata: PlateMetadata | null;
}) {
  const [pickedId, setPickedId] = useState<number | null>(null);

  const newestFirst = useMemo(
    () => [...scans].sort((a, b) => b.capture_date.localeCompare(a.capture_date)),
    [scans],
  );
  const shown =
    newestFirst.find((s) => s.scan_id === pickedId) ?? newestFirst[0];

  if (!shown) return null;

  const metadata = shown.metadata ?? plateMetadata;

  return (
    <div className="mb-8 grid gap-8 lg:grid-cols-[minmax(0,640px)_minmax(0,1fr)]">
      <div className="min-w-0">
        <SectionHeading>{title}</SectionHeading>
        <PlateImage
          key={shown.scan_id}
          path={shown.object_path}
          alt={`Scan from ${formatStamp(shown.capture_date)}`}
          className="w-full max-w-[640px] aspect-[5/7]"
          width={1280}
          fit="contain"
        />
        <div className="mt-2 text-sm text-stone-500">
          Scanned {formatStamp(shown.capture_date)}
        </div>

        {newestFirst.length > 1 && (
          <ul className="mt-4 flex max-w-[640px] gap-3 overflow-x-auto pb-2">
            {newestFirst.map((s) => (
              <li key={s.scan_id} className="w-[120px] shrink-0">
                <button
                  type="button"
                  onClick={() => setPickedId(s.scan_id)}
                  aria-pressed={s.scan_id === shown.scan_id}
                  aria-label={`Show scan from ${formatStamp(s.capture_date)}`}
                  className={`block w-full rounded-md border-2 p-0.5 ${
                    s.scan_id === shown.scan_id
                      ? "border-lime-700"
                      : "border-transparent hover:border-stone-300"
                  }`}
                >
                  <PlateImage
                    path={s.object_path}
                    className="h-[120px] w-full"
                    interactive={false}
                  />
                  <span className="mt-1 block text-center text-xs text-stone-500">
                    {formatDay(s.capture_date)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="min-w-0">
        {metadata && metadata.id !== plateMetadata?.id && (
          <p className="mb-4 text-sm text-stone-700">
            This scan:{" "}
            {[`Accession ${metadata.accession_name}`, metadata.custom_note]
              .filter(Boolean)
              .join(" · ")}
          </p>
        )}
        {metadata && !shown.metadata && (
          <p className="mb-4 text-xs italic text-stone-500">
            This scan has no metadata of its own. Showing the plate&apos;s.
          </p>
        )}
        <PlateSections sections={metadata?.gravi_scan_metadata_sections ?? []} />
      </div>
    </div>
  );
}

function formatDay(iso: string): string {
  return (
    formatScannerTime(iso, { year: "numeric", month: "short", day: "numeric" }) ??
    iso
  );
}

function formatStamp(iso: string): string {
  return (
    formatScannerTime(iso, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }) ?? iso
  );
}
