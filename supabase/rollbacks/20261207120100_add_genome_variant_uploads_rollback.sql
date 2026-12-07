-- Rollback for 20261207120100_add_genome_variant_uploads.sql
-- Manual break-glass only; nothing runs it automatically. Drops the variant set functions and
-- storage rules, and restores the writer upload rule for genome-references to the genome,
-- annotation and browser build files. Run it before the rollback of 20261207120000.

BEGIN;

DROP POLICY IF EXISTS admin_keep_finished_variant_files_delete ON storage.objects;
DROP POLICY IF EXISTS admin_keep_finished_variant_files_insert ON storage.objects;
DROP POLICY IF EXISTS admin_keep_finished_variant_files_update ON storage.objects;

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
    );

DROP FUNCTION IF EXISTS public.may_upload_variant_file(TEXT);
DROP FUNCTION IF EXISTS public.withdraw_genome_variant_set(BIGINT, TEXT);
DROP FUNCTION IF EXISTS public.abandon_genome_variant_set(BIGINT);
DROP FUNCTION IF EXISTS public.finish_genome_variant_set(BIGINT, JSONB, INTEGER, BIGINT);
DROP FUNCTION IF EXISTS public.add_genome_variant_samples(BIGINT, JSONB);
DROP FUNCTION IF EXISTS public._own_variant_set(BIGINT);
DROP FUNCTION IF EXISTS public.start_genome_variant_set(BIGINT, TEXT, JSONB, TEXT, TEXT, TEXT,
                                                        TEXT, TEXT);

NOTIFY pgrst, 'reload schema';

COMMIT;
