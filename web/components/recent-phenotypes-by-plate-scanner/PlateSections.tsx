export interface PlateSection {
  plate_section_id: string;
  medium: string | null;
  gravi_scan_metadata_section_plants: { plant_qr: string }[];
}

/** What is planted on a plate, as linked to one of its scans. */
export interface PlateMetadata {
  id: number;
  accession_name: string;
  custom_note: string | null;
  gravi_scan_metadata_sections: PlateSection[];
}

export function SectionHeading({ children }: { children: string }) {
  return (
    <h2 className="mb-2 text-sm uppercase tracking-widest text-stone-500">
      {children}
    </h2>
  );
}

export function PlateSections({ sections }: { sections: PlateSection[] }) {
  if (sections.length === 0) return null;
  return (
    <div className="mb-8">
      <SectionHeading>Sections</SectionHeading>
      <div className="space-y-1">
        {sections.map((section) => (
          <div key={section.plate_section_id} className="text-sm text-stone-700">
            <span className="font-medium">{section.plate_section_id}</span>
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
    </div>
  );
}
