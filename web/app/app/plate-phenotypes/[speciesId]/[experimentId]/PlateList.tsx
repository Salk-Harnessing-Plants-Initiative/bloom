import Link from "next/link";
import { PlateImage } from "@/components/recent-phenotypes-by-plate-scanner/PlateImage";
import { countOf, type PlateGroup } from "./plateGrouping";
import {
  SCANNER_TIME_NOTE,
  formatScannerTime,
} from "@/components/recent-phenotypes-by-plate-scanner/plate-times";

export function PlateList({
  plates,
  speciesId,
  experimentId,
  waveParam,
}: {
  plates: PlateGroup[];
  speciesId: string;
  experimentId: string;
  // URL wave key ("none" | "1" | …) so plate links stay scoped to this wave.
  waveParam: string;
}) {
  const plateHref = (plateId: string) =>
    `/app/plate-phenotypes/${speciesId}/${experimentId}/wave/${waveParam}/${encodeURIComponent(plateId)}`;

  const series = plates.filter((p) => p.series.length > 0);
  const singles = plates.filter((p) => p.series.length === 0);
  const mixed = series.length > 0 && singles.length > 0;

  return (
    <>
      <p className="mb-3 text-xs text-stone-500">{SCANNER_TIME_NOTE}</p>
      {series.length > 0 && (
        <section className="mb-8">
          {mixed && <GroupHeading>Time series</GroupHeading>}
          <ul className="space-y-4">
            {series.map((plate) => (
              <SeriesRow
                key={plate.plate_id}
                plate={plate}
                href={plateHref(plate.plate_id)}
              />
            ))}
          </ul>
        </section>
      )}
      {singles.length > 0 && (
        <section className="mb-8">
          {mixed && <GroupHeading>Single scans</GroupHeading>}
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-4">
            {singles.map((plate) => (
              <SingleCard
                key={plate.plate_id}
                plate={plate}
                href={plateHref(plate.plate_id)}
              />
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function GroupHeading({ children }: { children: string }) {
  return (
    <h2 className="mb-3 text-sm uppercase tracking-widest text-stone-500">
      {children}
    </h2>
  );
}

function SingleCard({ plate, href }: { plate: PlateGroup; href: string }) {
  const plants = plate.sections.reduce(
    (n, s) => n + s.gravi_scan_metadata_section_plants.length,
    0,
  );
  const media = [
    ...new Set(plate.sections.map((s) => s.medium).filter(Boolean)),
  ].join(", ");
  const scanned = formatScannerTime(plate.latestScan.capture_date, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
  return (
    <li className="rounded-lg border border-stone-200 bg-white p-3">
      <PlateImage
        path={plate.latestScan.gravi_images?.object_path ?? null}
        alt={plate.plate_id}
        className="w-full aspect-square"
      />
      <Link
        href={href}
        className="mt-2 block break-words text-base text-lime-700 hover:underline"
      >
        {plate.plate_id}
      </Link>
      {plate.accessionName && (
        <div className="text-sm text-stone-500">
          Accession {plate.accessionName}
        </div>
      )}
      <div className="text-xs text-stone-500">
        {plate.scans.length > 1
          ? `${plate.scans.length} scans · latest ${scanned ?? "—"}`
          : `Scanned ${scanned ?? "—"}`}
      </div>
      {plate.sections.length > 0 && (
        <div className="text-xs text-stone-400">
          {countOf(plate.sections.length, "section")} · {countOf(plants, "plant")}
        </div>
      )}
      {media && <div className="text-xs text-stone-400">Medium {media}</div>}
    </li>
  );
}

function SeriesRow({ plate, href }: { plate: PlateGroup; href: string }) {
  return (
    <li
      className="rounded-lg border border-stone-200 bg-white p-4"
    >
      <div className="flex gap-5">
        <PlateImage
          path={plate.latestScan.gravi_images?.object_path ?? null}
          alt={plate.plate_id}
          className="w-[160px] h-[160px] shrink-0"
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline gap-3 flex-wrap">
            <Link
              href={href}
              className="text-xl text-lime-700 hover:underline"
            >
              {plate.plate_id}
            </Link>
            {plate.accessionName && (
              <span className="text-sm text-stone-500">
                Accession {plate.accessionName}
              </span>
            )}
            <span className="text-sm text-stone-400">
              · {countOf(plate.series.length, "time point")}
              {plate.singles.length > 0 &&
                ` · ${countOf(plate.singles.length, "single scan")}`}
            </span>
          </div>

          <div className="mt-1 text-xs text-stone-500">
            Latest scan {formatDateTime(plate.latestScan.capture_date)}
          </div>

          {plate.sections.length > 0 ? (
            <div className="mt-3 space-y-1">
              {plate.sections.map((section) => (
                <div
                  key={section.plate_section_id}
                  className="text-sm text-stone-700"
                >
                  <span className="font-medium">
                    {section.plate_section_id}
                  </span>
                  {section.medium && (
                    <span className="ml-2 text-xs text-stone-400">
                      ({section.medium})
                    </span>
                  )}
                  <span className="ml-3 text-stone-500">
                    {section.gravi_scan_metadata_section_plants
                      .map((p) => p.plant_qr)
                      .join(", ") || (
                      <span className="italic text-stone-400">
                        no plants registered
                      </span>
                    )}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-3 text-xs italic text-stone-400">
              No section metadata registered
            </div>
          )}

          <div className="mt-3">
            <Link
              href={href}
              className="inline-flex items-center gap-1 rounded-md border border-stone-300 px-2 py-0.5 text-xs font-medium text-stone-700 hover:border-lime-700 hover:bg-lime-50 hover:text-lime-800"
            >
              Time series
              <span aria-hidden="true">→</span>
            </Link>
          </div>
        </div>
      </div>
    </li>
  );
}

export function formatDateTime(iso: string | null | undefined): string {
  return (
    formatScannerTime(iso, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }) ?? "—"
  );
}
