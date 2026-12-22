"use client";

import { useEffect, useState } from "react";
import { createClientSupabaseClient } from "@/lib/supabase/client";

interface PlateImageProps {
  path: string | null;
  alt?: string;
  className?: string;
  /** Pixel width requested for the inline image. */
  width?: number;
  /** `contain` shows the whole plate; `cover` fills the box and crops. */
  fit?: "cover" | "contain";
  /** False inside another control: a plain image that opens nothing. */
  interactive?: boolean;
}

// Plate-scanner objects live in the `graviscan-images` logical bucket;
// `gravi_images.object_path` already stores the path inside that bucket
// (e.g. `gravi-images/<filename>.tif`). Storage-api handles the tenant +
// backend-bucket translation internally — the front-end only owns the
// logical bucket name.
//
// Scanner uploads are TIFF; the browser can't decode TIFF natively. We
// rely on the transform layer (imgproxy / libvips) auto-converting to a
// web-renderable format based on the Accept header. The `format` field
// on the transform options is restricted by the staging storage-api
// version, so we leave it off and let the transformer pick.

const STORAGE_BUCKET = "graviscan-images";

async function getThumbUrl(path: string, width: number): Promise<string> {
  const supabase = createClientSupabaseClient();
  const { data } = await supabase.storage
    .from(STORAGE_BUCKET)
    .createSignedUrl(path, 3600, {
      transform: { width, quality: 80 },
    });
  return data?.signedUrl ?? "";
}

async function getFullUrl(path: string): Promise<string> {
  const supabase = createClientSupabaseClient();
  const { data } = await supabase.storage
    .from(STORAGE_BUCKET)
    .createSignedUrl(path, 3600, {
      transform: { width: 2400, quality: 85 },
    });
  return data?.signedUrl ?? "";
}

export function PlateImage({
  path,
  alt = "",
  className = "w-[160px] h-[160px]",
  width = 480,
  fit = "cover",
  interactive = true,
}: PlateImageProps) {
  const [thumb, setThumb] = useState<string | null>(null);
  const [full, setFull] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!path) return;
    getThumbUrl(path, width).then(setThumb);
    if (interactive) getFullUrl(path).then(setFull);
  }, [path, width, interactive]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open]);

  if (!path) {
    return (
      <div
        className={`${className} flex items-center justify-center rounded-md border border-dashed border-stone-300 bg-stone-50 text-xs text-stone-400`}
      >
        no image
      </div>
    );
  }

  if (failed || !thumb) {
    return (
      <div
        className={`${className} flex items-center justify-center rounded-md border border-dashed border-stone-300 bg-stone-50 text-xs text-stone-400`}
      >
        {failed ? "missing" : "loading…"}
      </div>
    );
  }

  const image = (
    <img
      src={thumb}
      alt={alt}
      className={`h-full w-full ${fit === "contain" ? "object-contain" : "object-cover"}`}
      onError={() => setFailed(true)}
    />
  );

  if (!interactive) {
    return (
      <div className={`${className} overflow-hidden rounded-md`}>{image}</div>
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`${className} block overflow-hidden rounded-md border border-stone-200 transition hover:border-lime-700`}
        aria-label={`Open ${alt || "image"} full view`}
      >
        {image}
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-6"
          onClick={() => setOpen(false)}
        >
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setOpen(false);
            }}
            className="absolute top-4 right-4 rounded-md bg-white/10 px-3 py-1 text-sm text-white hover:bg-white/20"
            aria-label="Close"
          >
            Close ✕
          </button>
          <img
            src={full ?? thumb}
            alt={alt}
            className="max-h-full max-w-full rounded-md"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </>
  );
}
