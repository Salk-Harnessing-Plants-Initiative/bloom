-- Rollback for 20261207120000_add_genome_variants.sql
-- Manual break-glass only; nothing runs it automatically. Drops genome_variant_sets and
-- genome_variant_samples, which forgets every variant set and its samples; delete the files
-- under <genome>/v<N>/variants/ in genome-references through the Storage API. Run the rollback
-- of 20261207120100 first.

BEGIN;

DROP TABLE IF EXISTS public.genome_variant_samples;
DROP FUNCTION IF EXISTS public.genome_variant_samples_guard();
DROP TABLE IF EXISTS public.genome_variant_sets;
DROP FUNCTION IF EXISTS public.genome_variant_sets_guard();
DROP FUNCTION IF EXISTS public.genome_variant_sets_number();
DROP FUNCTION IF EXISTS public.genome_variant_files_ok(JSONB);

COMMIT;
