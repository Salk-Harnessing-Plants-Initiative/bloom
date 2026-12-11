-- 20261207120100_add_genome_variant_uploads.sql
--
-- Loading a variant set. A writer starts a set for a ready genome version with its name, filters
-- and bloomctl version (and optionally its source), uploads the VCF pieces and their .csi
-- indexes to the folder it is given, adds the samples in batches (each with its Bloom accession
-- when known), and finishes the set with each file's SHA-256 and size and the sample and variant
-- counts; finishing checks every recorded file is stored at exactly that size, nothing else is
-- stored in the folder, and the set holds exactly that many samples, and makes it ready. A set
-- that stops is abandoned, which removes its samples; an admin withdraws a ready one. The files
-- are made by `bloomctl genome variants upload`. Only the caller's own uploading set's piece
-- names may be added, and nobody may add, replace or delete a ready or withdrawn set's files.
-- Forward-only; rollback in supabase/rollbacks/.

BEGIN;

SET LOCAL lock_timeout = '5s';

-- 1. Set functions -------------------------------------------------------------------------

-- Starts the next variant set of a ready genome version; returns the set and the folder to
-- upload its pieces to.
CREATE OR REPLACE FUNCTION public.start_genome_variant_set(
    p_version_id BIGINT,
    p_name TEXT,
    p_filters JSONB,
    p_cli_version TEXT,
    p_description TEXT DEFAULT NULL,
    p_citation TEXT DEFAULT NULL,
    p_doi TEXT DEFAULT NULL,
    p_source_url TEXT DEFAULT NULL
) RETURNS TABLE(variant_set_id BIGINT, set_number INTEGER, folder TEXT)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
#variable_conflict use_column
DECLARE
    v_user UUID := auth.uid();
    v_row public.genome_variant_sets%ROWTYPE;
BEGIN
    IF v_user IS NULL THEN
        RAISE EXCEPTION 'sign in to load a variant set' USING ERRCODE = '42501';
    END IF;
    IF p_filters IS NULL OR jsonb_typeof(p_filters) <> 'object' THEN
        RAISE EXCEPTION 'filters must be a JSON object' USING ERRCODE = '22023';
    END IF;
    -- Taken before the check, so a second start with the same name waits and is then refused
    -- here, not by the unique index.
    PERFORM 1 FROM public.genome_reference_versions v WHERE v.id = p_version_id
        FOR NO KEY UPDATE;
    IF EXISTS (SELECT 1 FROM public.genome_variant_sets s
                WHERE s.version_id = p_version_id AND lower(s.name) = lower(p_name)
                  AND s.status IN ('uploading', 'ready')) THEN
        RAISE EXCEPTION 'genome version % already has a variant set named %', p_version_id,
            p_name USING ERRCODE = '55000';
    END IF;
    -- genome_variant_sets_number checks the version is ready and sets the number and folder.
    INSERT INTO public.genome_variant_sets (version_id, set_number, name, description, citation,
                                            doi, source_url, filters, cli_version, folder,
                                            created_by)
    VALUES (p_version_id, 0, p_name, p_description, p_citation, p_doi, p_source_url, p_filters,
            p_cli_version, '', v_user)
    RETURNING * INTO v_row;
    RETURN QUERY SELECT v_row.id, v_row.set_number, v_row.folder;
END;
$$;

-- The signed-in user's set, locked; refuses one started by someone else.
CREATE OR REPLACE FUNCTION public._own_variant_set(p_set_id BIGINT)
RETURNS public.genome_variant_sets
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_row public.genome_variant_sets%ROWTYPE;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'sign in to load a variant set' USING ERRCODE = '42501';
    END IF;
    SELECT * INTO v_row FROM public.genome_variant_sets s WHERE s.id = p_set_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no variant set %', p_set_id USING ERRCODE = '22023';
    END IF;
    IF v_row.created_by <> auth.uid() THEN
        RAISE EXCEPTION 'variant set % was started by someone else', p_set_id
            USING ERRCODE = '42501';
    END IF;
    RETURN v_row;
END;
$$;

-- Adds 1 to 5,000 samples to the caller's uploading set; returns how many were new. Each is
-- {"sample_name", "accession"}, the accession a Bloom accession name or null. Sending a batch
-- again is safe: a sample already added with the same accession is skipped.
CREATE OR REPLACE FUNCTION public.add_genome_variant_samples(p_set_id BIGINT, p_samples JSONB)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_row public.genome_variant_sets%ROWTYPE := public._own_variant_set(p_set_id);
    v_count INTEGER;
    v_name TEXT;
BEGIN
    IF v_row.status <> 'uploading' THEN
        RAISE EXCEPTION 'variant set % is %, not uploading', p_set_id, v_row.status
            USING ERRCODE = '55000';
    END IF;
    IF p_samples IS NULL OR jsonb_typeof(p_samples) <> 'array'
       OR jsonb_array_length(p_samples) NOT BETWEEN 1 AND 5000 THEN
        RAISE EXCEPTION 'send 1 to 5000 samples at a time, as a JSON array'
            USING ERRCODE = '22023';
    END IF;
    SELECT r.sample_name INTO v_name
      FROM jsonb_to_recordset(p_samples) AS r(sample_name TEXT)
     WHERE r.sample_name IS NOT NULL
     GROUP BY r.sample_name HAVING count(*) > 1 ORDER BY r.sample_name LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'sample % appears more than once', v_name USING ERRCODE = '22023';
    END IF;
    SELECT r.accession INTO v_name
      FROM jsonb_to_recordset(p_samples) AS r(accession TEXT)
     WHERE r.accession IS NOT NULL
       AND NOT EXISTS (SELECT 1 FROM public.accessions a WHERE a.name = r.accession)
     ORDER BY r.accession LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'no accession named %', v_name USING ERRCODE = '22023';
    END IF;
    SELECT n.sample_name INTO v_name
      FROM jsonb_to_recordset(p_samples) AS n(sample_name TEXT, accession TEXT)
      LEFT JOIN public.accessions a ON a.name = n.accession
      JOIN public.genome_variant_samples s
        ON s.variant_set_id = p_set_id AND s.sample_name = n.sample_name
     WHERE s.accession_id IS DISTINCT FROM a.id
     ORDER BY n.sample_name LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'sample % was already added to variant set % with a different accession',
            v_name, p_set_id USING ERRCODE = '23505';
    END IF;

    INSERT INTO public.genome_variant_samples (variant_set_id, sample_name, accession_id)
    SELECT p_set_id, r.sample_name, a.id
      FROM jsonb_to_recordset(p_samples) AS r(sample_name TEXT, accession TEXT)
      LEFT JOIN public.accessions a ON a.name = r.accession
    ON CONFLICT (variant_set_id, sample_name) DO NOTHING;
    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;

-- Finishes the caller's set: every recorded file must be stored under the set's folder at
-- exactly the stated size, nothing else may be stored there, and the set must hold exactly
-- p_sample_count samples. Records the files and counts; returns the set number.
CREATE OR REPLACE FUNCTION public.finish_genome_variant_set(
    p_set_id BIGINT,
    p_files JSONB,
    p_sample_count INTEGER,
    p_variant_count BIGINT
) RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_row public.genome_variant_sets%ROWTYPE := public._own_variant_set(p_set_id);
    v_basename TEXT;
    v_name TEXT;
    v_stated BIGINT;
    v_stored BIGINT;
    v_samples INTEGER;
BEGIN
    IF v_row.status <> 'uploading' THEN
        RAISE EXCEPTION 'variant set % is %, not uploading', p_set_id, v_row.status
            USING ERRCODE = '55000';
    END IF;
    IF NOT public.genome_variant_files_ok(p_files) THEN
        RAISE EXCEPTION 'a variant set records each VCF piece and its .csi, numbered from '
                        'variants.0001, each with a 64 lowercase hex sha256 and a positive '
                        'bytes, and each piece with its contigs' USING ERRCODE = '22023';
    END IF;
    FOR v_basename IN SELECT k FROM jsonb_object_keys(p_files) AS k ORDER BY k
    LOOP
        v_name := v_row.folder || '/' || v_basename;
        v_stated := (p_files -> v_basename ->> 'bytes')::BIGINT;
        v_stored := public._storage_object_bytes('genome-references', v_name);
        IF v_stored IS NULL THEN
            RAISE EXCEPTION '% has not been uploaded', v_name USING ERRCODE = '22023';
        ELSIF v_stored IS DISTINCT FROM v_stated THEN
            RAISE EXCEPTION '% is % bytes in storage, not %', v_name, v_stored, v_stated
                USING ERRCODE = '22023';
        END IF;
    END LOOP;
    SELECT o.name INTO v_name FROM storage.objects o
     WHERE o.bucket_id = 'genome-references' AND starts_with(o.name, v_row.folder || '/')
       AND NOT p_files ? substr(o.name, length(v_row.folder) + 2)
     ORDER BY o.name LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION '% is stored but not recorded', v_name USING ERRCODE = '22023';
    END IF;
    IF p_variant_count IS NULL OR p_variant_count < 1 THEN
        RAISE EXCEPTION 'a variant set records at least one variant' USING ERRCODE = '22023';
    END IF;
    IF p_sample_count IS NULL OR p_sample_count < 1 THEN
        RAISE EXCEPTION 'a variant set records at least one sample' USING ERRCODE = '22023';
    END IF;
    SELECT count(*) INTO v_samples FROM public.genome_variant_samples s
     WHERE s.variant_set_id = p_set_id;
    IF v_samples <> p_sample_count THEN
        RAISE EXCEPTION 'variant set % holds % samples, not %', p_set_id, v_samples,
            p_sample_count USING ERRCODE = '22023';
    END IF;
    UPDATE public.genome_variant_sets
       SET status = 'ready', files = p_files, sample_count = v_samples,
           variant_count = p_variant_count, ready_at = now()
     WHERE id = p_set_id;
    RETURN v_row.set_number;
END;
$$;

-- Marks the caller's unfinished set abandoned and removes its samples; returns whether it
-- changed. Files it left stay in storage until an admin clears them; the set's number and
-- folder are not used again.
CREATE OR REPLACE FUNCTION public.abandon_genome_variant_set(p_set_id BIGINT)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
    v_row public.genome_variant_sets%ROWTYPE := public._own_variant_set(p_set_id);
BEGIN
    IF v_row.status = 'abandoned' THEN
        RETURN false;
    END IF;
    IF v_row.status <> 'uploading' THEN
        RAISE EXCEPTION 'variant set % is %, not uploading', p_set_id, v_row.status
            USING ERRCODE = '55000';
    END IF;
    DELETE FROM public.genome_variant_samples WHERE variant_set_id = p_set_id;
    UPDATE public.genome_variant_sets SET status = 'abandoned' WHERE id = p_set_id;
    RETURN true;
END;
$$;

-- Withdraws a ready set, with a reason. Runs with the caller's rights, so only bloom_admin can
-- change the row.
CREATE OR REPLACE FUNCTION public.withdraw_genome_variant_set(p_set_id BIGINT, p_reason TEXT)
RETURNS VOID
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
BEGIN
    UPDATE public.genome_variant_sets
       SET status = 'withdrawn', withdrawn_reason = p_reason
     WHERE id = p_set_id AND status = 'ready';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no ready variant set %', p_set_id USING ERRCODE = '22023';
    END IF;
END;
$$;

-- True for a piece name (variants.NNNN.vcf.gz or its .csi) in a set the caller started that is
-- still uploading.
CREATE OR REPLACE FUNCTION public.may_upload_variant_file(p_name TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.genome_variant_sets s
     WHERE s.status = 'uploading' AND s.created_by = auth.uid()
       AND starts_with(p_name, s.folder || '/')
       AND substr(p_name, length(s.folder) + 2) ~ '^variants\.[0-9]{4}\.vcf\.gz(\.csi)?$'
  );
$$;

REVOKE EXECUTE ON FUNCTION
    public.start_genome_variant_set(BIGINT, TEXT, JSONB, TEXT, TEXT, TEXT, TEXT, TEXT)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._own_variant_set(BIGINT) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.add_genome_variant_samples(BIGINT, JSONB)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.finish_genome_variant_set(BIGINT, JSONB, INTEGER, BIGINT)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.abandon_genome_variant_set(BIGINT)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.withdraw_genome_variant_set(BIGINT, TEXT)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.may_upload_variant_file(TEXT) FROM PUBLIC, anon, authenticated;

-- Sets are loaded with bloomctl, as a writer.
GRANT EXECUTE ON FUNCTION
    public.start_genome_variant_set(BIGINT, TEXT, JSONB, TEXT, TEXT, TEXT, TEXT, TEXT)
    TO bloom_writer;
GRANT EXECUTE ON FUNCTION public.add_genome_variant_samples(BIGINT, JSONB) TO bloom_writer;
GRANT EXECUTE ON FUNCTION public.finish_genome_variant_set(BIGINT, JSONB, INTEGER, BIGINT)
    TO bloom_writer;
GRANT EXECUTE ON FUNCTION public.abandon_genome_variant_set(BIGINT) TO bloom_writer;
GRANT EXECUTE ON FUNCTION public.withdraw_genome_variant_set(BIGINT, TEXT) TO bloom_admin;
GRANT EXECUTE ON FUNCTION public.may_upload_variant_file(TEXT) TO bloom_writer;

-- 2. Storage -------------------------------------------------------------------------------

-- bloom_writer may add the two files of a genome version it started that is still uploading, or
-- the file of an annotation build it started, or one of the five files of a browser build it
-- started, or a piece of a variant set it started. Replaces the policy of 20261109120100.
DROP POLICY IF EXISTS writer_insert_own_genome_upload ON storage.objects;
CREATE POLICY writer_insert_own_genome_upload ON storage.objects
    AS RESTRICTIVE
    FOR INSERT TO bloom_writer
    WITH CHECK (
        bucket_id <> 'genome-references'
        OR EXISTS (
            SELECT 1 FROM public.genome_reference_versions v
            WHERE v.status = 'uploading'
              AND v.created_by = auth.uid()
              AND objects.name IN (v.fasta_path, v.gtf_path)
        )
        OR public.may_upload_annotation_file(objects.name)
        OR public.may_upload_browser_file(objects.name)
        OR public.may_upload_variant_file(objects.name)
    );

-- A ready or withdrawn set's folder stays as it is, for bloom_admin too: nothing added,
-- replaced or deleted.
DROP POLICY IF EXISTS admin_keep_finished_variant_files_insert ON storage.objects;
CREATE POLICY admin_keep_finished_variant_files_insert ON storage.objects
    AS RESTRICTIVE
    FOR INSERT TO bloom_admin
    WITH CHECK (
        bucket_id <> 'genome-references'
        OR NOT EXISTS (
            SELECT 1 FROM public.genome_variant_sets s
            WHERE s.status IN ('ready', 'withdrawn')
              AND starts_with(objects.name, s.folder || '/')
        )
    );

DROP POLICY IF EXISTS admin_keep_finished_variant_files_update ON storage.objects;
CREATE POLICY admin_keep_finished_variant_files_update ON storage.objects
    AS RESTRICTIVE
    FOR UPDATE TO bloom_admin
    USING (
        bucket_id <> 'genome-references'
        OR NOT EXISTS (
            SELECT 1 FROM public.genome_variant_sets s
            WHERE s.status IN ('ready', 'withdrawn')
              AND starts_with(objects.name, s.folder || '/')
        )
    );

DROP POLICY IF EXISTS admin_keep_finished_variant_files_delete ON storage.objects;
CREATE POLICY admin_keep_finished_variant_files_delete ON storage.objects
    AS RESTRICTIVE
    FOR DELETE TO bloom_admin
    USING (
        bucket_id <> 'genome-references'
        OR NOT EXISTS (
            SELECT 1 FROM public.genome_variant_sets s
            WHERE s.status IN ('ready', 'withdrawn')
              AND starts_with(objects.name, s.folder || '/')
        )
    );

-- PostgREST serves RPCs from a cached schema.
NOTIFY pgrst, 'reload schema';

COMMIT;
