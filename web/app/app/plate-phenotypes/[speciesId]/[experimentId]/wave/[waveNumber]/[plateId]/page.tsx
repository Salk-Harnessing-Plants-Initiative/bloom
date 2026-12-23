import type { SupabaseClient } from "@supabase/supabase-js";
import {
  createServerSupabaseClient,
  getUser,
} from "@/lib/supabase/server";
import Mixpanel from "mixpanel";
import { PlateVideo } from "@/components/recent-phenotypes-by-plate-scanner/PlateVideo";
import { encodableFrameCount } from "@/components/recent-phenotypes-by-plate-scanner/plate-frames";
import {
  PlateTimeSeries,
  type TimePoint,
} from "@/components/recent-phenotypes-by-plate-scanner/PlateTimeSeries";
import {
  PlateSections,
  SectionHeading,
  type PlateMetadata,
} from "@/components/recent-phenotypes-by-plate-scanner/PlateSections";
import { PlateSingleScans } from "@/components/recent-phenotypes-by-plate-scanner/PlateSingleScans";
import {
  countOf,
  latestMetadata,
  parseWaveKey,
  splitByMode,
  waveLabel,
  type ModeScan,
} from "../../../plateGrouping";
import { Breadcrumb, formatExperimentName } from "../../../ui";

interface ScanRow extends ModeScan {
  id: number;
  capture_date: string;
  gravi_images: { object_path: string } | null;
  gravi_scan_metadata_accession: PlateMetadata | null;
}

// frame_count is nullable: rows written before it existed have none, and the
// service treats a null count as a reason to re-render rather than keep.
interface PlateVideoRow {
  object_path: string;
  generated_at: string | null;
  frame_count: number | null;
}

interface ExperimentRow {
  id: number;
  name: string;
  species: { id: number; common_name: string | null } | null;
}

export default async function WavePlateDetail({
  params,
}: {
  params: Promise<{
    speciesId: string;
    experimentId: string;
    waveNumber: string;
    plateId: string;
  }>;
}) {
  const { speciesId, experimentId, waveNumber, plateId } = await params;
  const decodedPlateId = decodeURIComponent(plateId);
  const wave = parseWaveKey(waveNumber);

  const user = await getUser();
  const mixpanel = process.env.MIXPANEL_TOKEN
    ? Mixpanel.init(process.env.MIXPANEL_TOKEN)
    : null;
  mixpanel?.track("Page view", {
    distinct_id: user?.email,
    url: `/app/plate-phenotypes/${speciesId}/${experimentId}/wave/${waveNumber}/${plateId}`,
  });

  const [experiment, scans, video] = await Promise.all([
    getExperiment(Number(experimentId)),
    getPlateScans(Number(experimentId), decodedPlateId, wave),
    getPlateVideo(Number(experimentId), decodedPlateId, wave),
  ]);

  const trail = [
    { label: "All species", href: "/app/plate-phenotypes" },
    {
      label: experiment?.species?.common_name || "Species",
      href: `/app/plate-phenotypes/${speciesId}`,
      capitalize: true,
    },
    {
      label: experiment ? formatExperimentName(experiment.name) : "Experiment",
      href: `/app/plate-phenotypes/${speciesId}/${experimentId}`,
    },
    {
      label: waveLabel(wave),
      href: `/app/plate-phenotypes/${speciesId}/${experimentId}/wave/${waveNumber}`,
    },
    { label: decodedPlateId },
  ];

  if (!experiment) {
    return (
      <div>
        <Breadcrumb trail={trail} />
        <div className="text-neutral-500 italic">Experiment not found.</div>
      </div>
    );
  }

  if (!scans) {
    return (
      <div>
        <Breadcrumb trail={trail} />
        <div role="alert" className="text-sm text-red-700">
          Could not load this plate&apos;s scans. Reload the page to try again.
        </div>
      </div>
    );
  }

  // Read through the scans: plate ids repeat across experiments, so matching on
  // plate and wave alone could show another experiment's accession.
  const metadata = latestMetadata(scans);
  const sections = metadata?.gravi_scan_metadata_sections ?? [];

  const { series, singles } = splitByMode(scans);
  const hasSeries = series.length > 0;
  // A stored video stays reachable even when the plate has only single scans.
  const showVideo = hasSeries || video !== null;
  const counts = [
    hasSeries ? countOf(series.length, "time point") : null,
    singles.length > 0
      ? countOf(singles.length, hasSeries ? "single scan" : "scan")
      : null,
    countOf(sections.length, "section"),
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <div>
      <Breadcrumb trail={trail} />

      <div className="mb-6">
        <div className="text-3xl font-serif italic mb-1 select-none">
          {decodedPlateId}
        </div>
        <div className="text-sm text-stone-500">
          {[
            metadata?.accession_name
              ? `Accession ${metadata.accession_name}`
              : null,
            waveLabel(wave),
            metadata?.custom_note ?? null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </div>
        <div className="mt-2 text-lg font-medium text-stone-700">
          {counts}
        </div>
      </div>

      {scans.length === 0 && (
        <div className="mb-8 text-sm italic text-stone-400">
          No scans captured yet.
        </div>
      )}

      {hasSeries && (
        <div className="mb-8">
          <SectionHeading>Time points</SectionHeading>
          <PlateTimeSeries points={series.map(toTimePoint)} />
        </div>
      )}

      {singles.length > 0 ? (
        <PlateSingleScans
          title={hasSeries || singles.length > 1 ? "Single scans" : "Scan"}
          scans={singles.map((s) => ({
            ...toTimePoint(s),
            metadata: s.gravi_scan_metadata_accession,
          }))}
          plateMetadata={metadata}
        />
      ) : (
        <PlateSections sections={sections} />
      )}

      {showVideo && (
        <div className="mb-8">
          <SectionHeading>Growth time-lapse</SectionHeading>
          <PlateVideo
            experimentId={Number(experimentId)}
            plateId={decodedPlateId}
            waveNumber={wave}
            objectPath={video?.object_path ?? null}
            storedFrames={video?.frame_count ?? null}
            availableFrames={encodableFrameCount(scans)}
          />
        </div>
      )}
    </div>
  );
}

function toTimePoint(s: ScanRow): TimePoint {
  return {
    scan_id: s.id,
    capture_date: s.capture_date,
    cycle_number: s.cycle_number,
    object_path: s.gravi_images?.object_path ?? null,
  };
}

async function getExperiment(
  experimentId: number,
): Promise<ExperimentRow | null> {
  const supabase = await createServerSupabaseClient();
  const { data, error } = await (supabase as unknown as SupabaseClient<unknown>)
    .from("gravi_experiments")
    .select("id, name, species(id, common_name)")
    .eq("id", experimentId)
    .single();
  if (error) {
    console.error("[wave plate detail] experiment fetch error:", error);
  }
  return (data as ExperimentRow | null) ?? null;
}

// Growth video for one plate IN ONE WAVE — gravi_plate_videos is keyed
// (experiment, plate, wave), so filtering on wave_number returns this wave's
// time-lapse, not another wave's.
async function getPlateVideo(
  experimentId: number,
  plateId: string,
  wave: number | null,
): Promise<PlateVideoRow | null> {
  const supabase = await createServerSupabaseClient();
  let query = (supabase as unknown as SupabaseClient<unknown>)
    .from("gravi_plate_videos")
    .select("object_path, generated_at, frame_count")
    .eq("experiment_id", experimentId)
    .eq("plate_id", plateId);
  query = wave === null ? query.is("wave_number", null) : query.eq("wave_number", wave);

  const { data, error } = await query
    .order("generated_at", { ascending: false })
    .limit(1)
    .maybeSingle();
  if (error) {
    console.error("[wave plate detail] video fetch error:", error);
  }
  return (data as PlateVideoRow | null) ?? null;
}

// Scans for one plate IN ONE WAVE — filtered by wave_number so timepoints are
// this wave's only (not every wave's Plate_N merged together). Null if the load failed.
async function getPlateScans(
  experimentId: number,
  plateId: string,
  wave: number | null,
): Promise<ScanRow[] | null> {
  const supabase = await createServerSupabaseClient();
  let query = (supabase as unknown as SupabaseClient<unknown>)
    .from("gravi_scans")
    .select(
      "id, cycle_number, capture_date, gravi_images(object_path), gravi_scan_sessions(scan_mode), gravi_scan_metadata_accession(id, plate_id, accession_name, wave_number, custom_note, gravi_scan_metadata_sections(plate_section_id, medium, gravi_scan_metadata_section_plants(plant_qr)))",
    )
    .eq("experiment_id", experimentId)
    .eq("plate_id", plateId);
  query = wave === null ? query.is("wave_number", null) : query.eq("wave_number", wave);

  const { data, error } = await query.order("capture_date", { ascending: true });
  if (error) {
    console.error("[wave plate detail] scans fetch error:", error);
    return null;
  }
  return (data as ScanRow[] | null) ?? [];
}
