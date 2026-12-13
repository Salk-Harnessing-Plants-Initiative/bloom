# Changelog

All notable changes to `bloomctl` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [PEP 440](https://peps.python.org/pep-0440/) versioning
(pre-releases are published to PyPI as `aN`/`bN`/`rcN`).

## [Unreleased]

## [0.1.0a22] - 2026-12-07 — dataset source; download one library

### Added

- `genome variants upload <name>.vN <vcf>...` loads population VCFs onto a genome version as a
  variant set: genotypes only, sites filtered (`PASS`, minor allele ≥ 5%, ≤ 20% missing by
  default; `--min-maf`, `--max-missing`, `--all-sites`, `--keep-samples`), written as bgzip
  pieces under 500 MB with `.csi` indexes. Contigs, sort order and REF alleles are checked
  against the version's browser build first; `--accessions` links samples to Bloom accessions;
  `--dry-run` reports what would be stored. `genome variants list` and `download` show and fetch
  sets.
- `scrna hdf5 upload --origin hpi|public [--accession ID] [--citation TEXT]` records where a
  dataset's data came from in `metadata.source`, so the dataset list shows "Public" for a
  public study; `public` needs `--accession` or `--citation`. The source is recorded when the
  dataset is registered, and a load that would continue a dataset recorded with other values is
  refused.
- `scrna hdf5 upload --group-attempt ID` records the combine attempt a run group's dataset is
  loaded for, and refuses a dataset another attempt started. Set by the pipeline.
- `scrna hdf5 download <dataset> --sample LIBRARY` writes one library's cells from a combined
  dataset, with the clusters and UMAP of the whole dataset and without the neighbour graph,
  after checking the stored file's fingerprint. A library Bloom doesn't hold is refused before
  the download; if Bloom can't check in time, the downloaded file is checked instead. It reads
  only that library's rows, and refuses a file that keeps data in other files.

### Changed

- bloomctl needs anndata 0.12.10 or later and h5py 3.11 or later.

## [0.1.0a21] - 2026-12-01 — download one wave; load genotype DE

### Added

- `scrna de load <dataset> <file> --key KEY [--genotypes G1 G2]` adds a differential expression
  result to a loaded dataset, from the file it was loaded from (checked by fingerprint). It
  takes each cluster against the rest, each against one cluster, or, with `--genotypes`, two
  genotypes within each cluster, checked against the block's own group and reference; a
  cluster whose column has no results is stored as not tested, and one with no column gets no
  row. A rerun continues a stopped load.
- `cyl waves list` shows an experiment's waves with each wave's number, name and scan count
  (`--experiment-id`, or `--experiment-name` with `--species`; table, `--output csv|json`). Counts
  use `cyl download`'s default age window (0–1000 days), so they match what a wave download
  fetches; scans with no recorded plant age are not counted, and a download without
  `--plant-qr-code` leaves them out.
- `cyl download --wave-number N` downloads one wave. It works with the age window or with
  `--plant-qr-code`, and is refused with `--scan-id`. The wave is recorded with the download, so a
  folder filled for one wave refuses another wave or a whole-experiment run. A folder made with
  `--wave-number` needs this version or later to resume: an older bloomctl doesn't know the wave
  and would add the rest of the experiment to it.
- `cyl download --limit` help says a limited sample isn't a fixed set of scans between runs.

### Fixed

- `scrna hdf5 upload --de-key` names a DE run `scanpy-<method>-one-vs-rest` only for scanpy's
  own methods (`wilcoxon`, `t-test`, `t-test_overestim_var`, `logreg`); any other method keeps
  the file's text. Scanpy runs keep their name and hash. A load of a non-scanpy file stopped
  before this release can't be resumed after it; an admin has to look at that dataset.

## [0.1.0a20] - 2026-11-10 — genome browser builds

### Added

- `genome index <name>.vN` builds a ready genome version's files for the genome browser (bgzip
  FASTA with `.fai` and `.gzi`, and the genes as position-ordered bgzip GFF3 with `.tbi`, made
  from the GTF), uploads them, and records every gene's position. A failure or stop signal
  abandons the build, and a stop at any point removes the temporary files;
  `--replace-unfinished` clears your own stopped build. A database timeout or lock error exits 1
  (worth retrying). Values that could read as HTML (`<`, `>`) are removed from the browser's
  gene details. Needs the new `genome-index` extra (`pip install 'bloomctl[genome-index]'`).
- `genome list` shows each version's newest browser build and its status.

### Changed

- `genome upload` checks the whole GTF against the FASTA before sending: every line on a contig
  the FASTA has and within its length, starts and ends in order, one contig per gene, one gene
  per transcript, and Bloom's 200-character limits; a repeated FASTA contig is refused too. The
  message names the line, gene or contig. Attribute values may be quoted or not (GENCODE's
  `exon_number 1;`). IDs holding `<`, `>`, `"` or a control character, contig names holding
  unusual whitespace, `%`, `<` or `>`, and GTFs over 1,000,000 genes or 3,000,000 transcripts
  are refused. Genes kept as one span over several `gene` lines, and lines without a `gene_id`,
  are listed on stderr.
- An upload whose session runs out before a file starts signs in again, as it already did
  part-way through a file.
- A stop signal that was ignored (a run under `nohup`) stays ignored while a command writes.

## [0.1.0a19] - 2026-10-21 — parallel gene uploads no longer collide

### Fixed

- `scrna hdf5 upload` no longer stops with "deque mutated during iteration" while uploading gene
  counts. Each upload thread now sends through its own storage connection; sharing one HTTP/2
  connection between threads corrupted its header table.

### Changed

- Needs `supabase` 2.31 or newer (was 2.0), the version the per-thread connections were tested with.

## [0.1.0a18] - 2026-10-21 — resend dropped gene uploads

### Fixed

- `scrna hdf5 upload` sends a gene's counts file again, up to three times, when the connection
  drops or storage answers with a server error, instead of stopping the whole load. Re-sending
  only replaces the same file; other writes still stop at once when their outcome is unknown.

## [0.1.0a17] - 2026-10-20 — GO and pathway results

### Added

- `genome annotation upload` records a genome version's GO and pathway annotation file as its
  next build (abandoned if the upload or finish fails); `genome annotation download` fetches its
  ready build, checked against Bloom's record, exiting 4 while one is still uploading and 3 when
  there is none.
- `scrna enrichment upload` records a dataset's GO and pathway enrichment against an annotation
  build, with the pipeline job that made it, linking the dataset to the build's genome version
  when it has none.
- When a failed annotation or enrichment upload can't be cancelled, both commands keep the
  upload's own error and say to ask a Bloom admin to clear the partial upload.

## [0.1.0a16] - 2026-10-15 — members upload new genomes

### Changed

- `genome upload` accepts any signed-in member (`bloom_user`) for a new genome, uploaded as its
  first version. Adding a version to an existing genome still needs a writer login; a member is
  refused before anything is prepared or sent. A member's failed upload is not abandoned: the
  command says the name is now taken and an admin can clear it, or, when Bloom can't report the
  version's state, says to check it with `genome list` rather than guessing.
- On a Bloom server that doesn't yet let members upload genomes, a member is told so, with
  nothing sent, instead of a raw permission error.

## [0.1.0a15] - 2026-10-14 — faster gene counts

### Changed

- `scrna hdf5 upload` uploads the per-gene counts 8 at a time instead of one by one, so a
  dataset with tens of thousands of genes loads in minutes rather than over an hour. A gene is
  still recorded only once its object is stored, and a stopped load continues with the genes
  not yet recorded.

## [0.1.0a14] - 2026-10-13 — any number of clusters

### Changed

- `scrna hdf5 upload` no longer refuses a file whose `--annotation` has more than 23 labels.
  The first 23 keep their colours, and each further one gets a generated colour of its own,
  the same every time, so a pipeline run's finer Leiden clustering loads.

## [0.1.0a13] - 2026-10-12 — each cluster's differential expression

### Added

- `scrna hdf5 upload --de-key KEY` loads a one-vs-rest differential expression from the file's
  `uns[KEY]` (scanpy's `rank_genes_groups`, each `--annotation` cluster against the rest) with
  the dataset: one DE run, a comparison per cluster, every tested gene, and each cluster's
  size, centre and top markers, so the expression page's cluster panel and Genes tab are
  filled. It is refused unless it compares the annotation's clusters with the rest; a stopped
  load continues it. The pipeline passes `--de-key de`.

## [0.1.0a12] - 2026-10-12 — reference genomes: upload, list and download

### Added

- `genome upload NAME --fasta FILE --gtf FILE` stores a reference genome's FASTA and GTF in
  Bloom as the genome's next version, for the Cell Ranger workflow. Both files are checked and
  gzipped before anything is sent, and a version whose upload stops part-way is abandoned.
- `genome list` shows every reference genome with its species and versions, and each
  version's status (`ready`, `uploading`, `abandoned`, `withdrawn`); `--output json|csv` gives
  one record per version.
- `genome download NAME[.vN]` fetches a ready version's FASTA and GTF (the newest ready one by
  default), checked against the SHA-256 and size Bloom recorded; `--unzip` writes them unzipped
  for `cellranger mkref`, and `--version-file` records the exact version. A file already in
  place is kept, and a different one is never overwritten. It prints the version as `NAME.vN`,
  and exits `3` when the version isn't available or a file doesn't match (not worth retrying)
  and `1` for other failures.

## [0.1.0a11] - 2026-10-07 — each dataset knows the run that generated it

### Added

- `scrna hdf5 upload --run-id ID` records the RNA-seq run a dataset is loaded for, so the
  pipeline can link the run to its own dataset, and refuses to continue a dataset another run
  or a person started. Uploads without it are unchanged.

## [0.1.0a10] - 2026-10-06 — the pipeline can load its datasets

### Changed

- `scrna hdf5 upload` also accepts the pipeline's login (`bloom_workflows`), so a Cell Ranger
  run can load its own dataset.

## [0.1.0a9] - 2026-10-05 — single-cell upload loads the dataset

### Changed

- `scrna hdf5 upload` runs every check first, then shows what the file holds (cells, genes,
  UMAP, layers, normalization, `obs` columns) on the terminal and asks before sending it.
  **Scripts must now pass `--yes`**: without a terminal the command refuses rather than
  waiting for an answer. `--dry-run` signs in, runs every check including the size and the
  normalization record, and stops before sending (bloom #1053).
- `scrna hdf5 upload` loads the dataset it stores. After the file, it registers or continues
  the dataset named by `--name` within `--species` and writes its cell types and cells (with
  their UMAP positions), plus genotypes, labels and label sources when `--genotype-column`,
  `--facet` and `--source-column` name them. **`--name`, `--species` and `--annotation` are
  now required**, so scripts that upload need them as well as `--yes`. `--create` registers
  a new dataset. `--add-labels` adds labels to one already loaded from the file, keeping the
  labels it has. The file's `uns['normalization']` is recorded with the dataset and sets the
  colour-bar units unless `--expression-units` is given. A stopped or interrupted load
  continues when the same command is run again. bloomctl now depends on `anndata`
  (bloom #1057).
- `scrna hdf5 upload` writes each gene's counts after the cells: a row per gene and one object
  per gene under `counts/<name>_<dataset id>_/`, read from the matrix a block of genes at a
  time. The dataset is finished only once the counts are in, and one finished without them
  gets them on the next run, showing as unfinished until they are all in.
  `--expect-nonzero GENE=COUNT` pins a gene's non-zero cell count (bloom #1061).
- `scrna hdf5 upload --umap-key NAME` names a UMAP stored under another name than
  `obsm['X_umap']` (bloom #1057).

## [0.1.0a8] - 2026-10-02 — one-command install + PyPI page by data type

### Changed

- `h5py` and `numpy` are regular dependencies, so a plain install can run `scrna hdf5 upload`.
  The `scrna` extra is gone; an old `bloomctl[scrna]` install command still works and installs
  the same thing, with a warning that the extra no longer exists.
- If h5py or numpy is missing or broken, `scrna hdf5 upload` names the installed bloomctl
  version and the command that reinstalls it.
- The PyPI page is reorganised into numbered sections (Install, Log in, Cylinder, Plate,
  Single-cell, Pipelines), each with its own quickstart, tips and commands. Staging login moved
  to a Bloom team section; examples say what they refer to and name their output folder.

### Fixed

- `cyl ingest-result`/`cyl batch-ingest-result`: when `ARGO_WORKFLOW_NAME` is set and an
  already-ingested envelope's re-delivery could not update this workflow's
  `cyl_pipeline_run_scans` row (`was_noop: true`, `status_update_matched: false`), the failure
  message now says what happened: already ingested as `source_id` N, nothing was written, and
  this workflow's row for that source's scan was not updated. It used to reuse the message for a
  written delivery, which said "write-back succeeded" and that the trait/blob data was correct,
  and that the row might still be queued, though it can already be `'written'` with another
  source. The outcome is unchanged: `failed` and non-retriable in a batch, a non-zero exit for
  `ingest-result` (bloom #900).
- A re-delivery under a new `ARGO_WORKFLOW_NAME` of a source first written outside any Bloom
  run (a manual `cyl ingest-result`, or a hand-submitted Workflow) now reports the benign
  `skipped` no-op, as one first written by a Bloom run already did, provided the source's scan
  can be resolved and this Workflow's row for that scan is neither `'failed'` nor linked to another
  source; otherwise it reports the failure above. The fix is server-side (the write-back RPC now
  finds the scan from the source's own record, bloom PR #1001) and needs no newer `bloomctl`.
  This corrects 0.1.0a7's bloom #875 entry below, which said such re-deliveries reported
  `skipped` unconditionally; until that RPC change it held only when an earlier Bloom run's row
  carried the source (bloom #900).

## [0.1.0a7] - 2026-09-30 — single-cell dataset files + per-run manifests

### Added

- `scrna hdf5 upload`, `scrna hdf5 download` and `scrna hdf5 list`: a single-cell dataset's whole
  AnnData file (`.h5ad`) goes into the `scrna` bucket's `h5ad/` folder gzipped as it
  is, named by the SHA-256 of the uncompressed file, and comes back out checked
  against it. `upload` needs a writer or admin login, checks the file's structure
  before sending anything (unique cell and gene IDs, a finite `X`, an
  `obsm['X_umap']` held to the loader's own limits on coordinate size and on cells
  piled at one point, a `uns['normalization']` block saying how `X` was made, and
  every array's values held in the file itself rather than reached through a link),
  and resumes an interrupted transfer when run again. Because the object's name is
  the fingerprint of its contents, storage already holding that name means it holds
  this very file, byte for byte, and the command says so instead of sending it again.
  `download` takes a dataset's name or id, or `--checksum`, and writes the file only
  once its fingerprint matches. `list` needs any login and reports what the bucket
  holds — each object's fingerprint, size in bytes and arrival time, and the dataset
  recording that fingerprint where one does; `--file` fingerprints a local file and
  says whether it is already stored. A session that expires mid-transfer is renewed from
  the credentials already on disk and the transfer carries on, so an upload or download
  that outlasts its login does not have to be started again. The structure check needs
  the new optional extra: `pip install 'bloomctl[scrna]'`, which the published image now
  carries.

- `cyl ingest-result`/`cyl batch-ingest-result` now link write-back to the
  originating pipeline run when the `ARGO_WORKFLOW_NAME` environment
  variable is set (Argo sets it automatically inside the write-back
  container): a successful ingest marks the matching `cyl_pipeline_run_scans`
  row `'written'`, and `batch-ingest-result` closes out any scan that never
  produced a result as `'failed'` once the batch is done. Feeds
  `cyl_pipeline_runs.done_count`/`failed_count` (bloom #716/#696). Manual/
  ad-hoc invocation with the variable unset is unaffected.

- `cyl create-test-scan --poison | --good --frames-dir <dir>`: a developer tool that creates one
  synthetic cylinder scan in the staging test experiment `A4-PIPELINE-E2E-TEST` only, either one
  that fails to download (`--poison`) or a real one from frame images you supply (`--good`).

- The PyPI project page documents `scrna hdf5 upload`, `download` and `list`, and the
  `bloomctl[scrna]` extra that upload needs.

### Changed

- **Breaking:** `cyl batch-download-for-predict` names its `RunManifest` per run and
  replaces it instead of merging. Inside Argo the file is
  `run_manifest.<ARGO_WORKFLOW_NAME>.json`; without `ARGO_WORKFLOW_NAME` it stays
  `run_manifest.json`. Either way it now holds only the `scan_key`s *this* invocation
  staged or skipped, so running twice into one `out_dir` keeps only the second run's keys,
  and an older `run_manifest.json` beside a per-run file is left alone. An
  `ARGO_WORKFLOW_NAME` that cannot name a file exits `1` before anything is staged
  (bloom #934).
- **Breaking:** `cyl batch-ingest-result` reads the run's manifest by name
  (`run_manifest.<ARGO_WORKFLOW_NAME>.json`, falling back, with
  `ARGO_WORKFLOW_NAME` set, to a `run_manifest.json` only if that file names this run). When `ARGO_WORKFLOW_NAME` is set and there is no manifest for
  this run — neither file, or only a legacy file naming another run — it ingests nothing
  (instead of every envelope in the directory, or another run's scope), reports a failed
  `<run-manifest>` entry, still closes out the workflow's unresolved scans with a message
  saying no run manifest reached write-back, and exits `1`. Without `ARGO_WORKFLOW_NAME`,
  behavior is unchanged (bloom #934).
- **Breaking:** `cyl ingest-result` and `cyl batch-ingest-result` use one whitespace-stripped
  run id (`pipeline_run_id_from_env()`) for the run manifest, `p_argo_workflow_name` and the
  reconciliation call, so they can never target different workflow names. A blank
  `ARGO_WORKFLOW_NAME` is now the same as unset (bloom #934).
- Bumped the `sleap-roots-contracts` floor to `>=0.1.0a9` for per-run run-manifest naming
  and `load_run_manifest` (#934).

### Fixed

- `cyl ingest-result`/`cyl batch-ingest-result` with `--predictions-dir`:
  re-delivering an already-ingested envelope no longer fails when the producer
  regenerated its `.slp` files. `predict`'s output is not byte-reproducible, so
  the same inputs yield the same `idempotency_key` but different bytes; because
  the object path embeds that key, the upload hit its own refuse-to-overwrite
  guard before reaching the RPC's first-writer-wins gate, and the whole
  delivery failed. The `idempotency_key` is now checked against
  `cyl_trait_sources` before uploading, so such a re-delivery is the benign
  `skipped` no-op it was always documented to be
  (talmolab/sleap-roots-pipeline#76). The check runs after the manifest is
  read, so a missing or malformed manifest, a missing `.slp`, and a conflicting
  pre-existing `blobs` entry still fail fast exactly as before; checksum
  verification is part of the upload and so is skipped on the no-op path, where
  the local bytes are never stored. If the check itself fails — most likely
  because the new `SELECT (idempotency_key)` grant has not reached that
  deployment yet — the command warns and falls back to its previous behaviour
  rather than failing the envelope. That degradation is reported, not just
  logged: `batch-ingest-result` gains a `warning` field on each item in
  `--json` and a `WARNING` line in the summary, and `ingest-result` echoes it
  to stderr, because the log sink is unreadable in the Argo deployment.

- `cyl ingest-result`/`cyl batch-ingest-result`: a manifest naming a `.slp`
  file that does not exist now fails during blob construction rather than only
  during upload, so the failure is reported whether or not the envelope was
  already ingested.

- The path-collision error no longer asserts that the conflicting bytes belong
  to no ingested result — the check that would establish that fails open, so
  the message states it as inference and tells the operator to confirm no
  `cyl_scan_intermediates` row references the object before removing it. It
  also names an identity that can actually remove it; the write-back identity
  holds no DELETE on that bucket.

- `cyl batch-ingest-result`: an envelope file that can't be read as UTF-8
  (e.g. one truncated mid-write by an OOM-killed producer) is now isolated to
  its own failed entry, instead of aborting the rest of the batch and
  skipping the end-of-batch reconciliation call. A failure of the
  reconciliation call itself is likewise isolated — reported as its own
  failed entry in the batch summary/`--json` output rather than crashing the
  command — and a successful reconciliation now logs how many scans it
  closed out.
- `bloomctl cyl batch-download-for-predict` now exits `3` (not `1`) when at least one scan in
  the batch failed — one scan or every scan, distinguishing that from a full crash (a usage
  error or manifest-lock/write failure still exits `2`/`1`) — mirrors
  `sleap_roots_predict`/`trait_extractor`'s existing `0`/`3` convention. Full success, an
  all-skipped batch, or empty input still exit `0`; check the written `RunManifest` or
  `--json` output for which scans, if any, actually staged (#772).
- `cyl ingest-result`/`cyl batch-ingest-result`: re-delivering an already-ingested envelope
  under a **new** `ARGO_WORKFLOW_NAME` (a fresh pipeline run over an already-ingested scan) no
  longer reports failure. The write-back RPC's own idempotency check is server-side — no
  `bloomctl` code changed — so this is a behavior change observable only from the command's
  exit code and reported outcome: it is now the same benign `skipped` no-op an intra-workflow
  retry already was, instead of a `failed`, non-retriable result that a run's `failed_count`
  would count against real, correctly-written data (bloom #875).

## [0.1.0a6] - 2026-08-25 — plate download on the PyPI page

### Fixed

- The PyPI project page now documents `plate download`. `pyproject.toml` ships
  `README.pypi.md`, not `README.md`, and only the latter had been updated — so the page for
  `0.1.0a5`, whose headline feature is plate download, described only cylinder downloads. Adds a
  plate quickstart and a Commands row. The published `0.1.0a5` page cannot be changed; PyPI
  renders the description baked into each distribution, so this takes effect with the next
  release.

## [0.1.0a5] - 2026-08-24 — plate download + shared download mechanism

### Added

- `bloomctl cyl download-for-predict` / `batch-download-for-predict` now fetch a scan's frames
  through a configurable worker pool (`-n`/`--workers`, 1-64, default 8) instead of one at a
  time — the same pattern PR #623 already applied to `cyl download` (#652). `--workers 1` runs
  sequentially with no pool at all. The per-frame worker is built on the same shared `download_to`
  primitive `plate download` already uses (rather than re-deriving download/atomic-write/retry
  logic), so it also gains `download_to`'s disk-full protection for the first time — at any
  `--workers` value, including `--workers 1`, a full disk or spent quota now stops further
  queued frames instead of letting each one independently fail.

- `bloomctl cyl batch-download-for-predict` now writes/merges a
  `sleap_roots_contracts.RunManifest` (`run_manifest.json`) into `OUT_DIR` after every scan
  in the invocation is processed, recording every usable (`ok` or `skipped`) `scan_key` — a
  downstream consumer can read this to know which scans are safely usable, correct even
  across multiple invocations sharing one `out_dir` (merges rather than overwrites).
  `pipeline_run_id` is sourced from `ARGO_WORKFLOW_NAME` when set, or a generated
  `local-<8 hex chars>` placeholder outside Argo. Bumped the `sleap-roots-contracts` floor to
  `>=0.1.0a7` for `RunManifest`/`RUN_MANIFEST_FILENAME` (#653).

- `bloomctl cyl batch-download-for-predict` now holds a per-scan lock (scoped to
  `out_dir/.locks/{scan_key}.lock`) around each scan's skip-check through its sidecar write,
  and a separate lock around the manifest read-merge-write — closing a race where two invocations
  targeting the same scan_id could both pass the skip-check and clobber each other's writes
  (#533). A stale lock (past `--lock-staleness-seconds`, default `900`, new option) is
  reclaimed rather than permanently wedging the directory.

- `bloomctl plate download` — pull a plate (GraviScan) experiment or single scan out of Bloom:
  `plates.csv`, `plate_sections.csv`, and the plate images. Selected the same way as
  `cyl download` (`--experiment-id` / `--scan-id` / `--experiment-name` with `--species`), and
  narrowed with `--plate-id`, `--wave-number` or `--session-id`. Until now there was no way to
  get plate images out in bulk — a continuous session is one image per plate per cycle, which is
  thousands of files, and the only route was clicking through the web UI one at a time.
  An ambiguous `--experiment-name` lists each candidate's rig, because plate experiments are
  unique on _(species, name, system)_ and one name can legitimately exist on two rigs.
  Needs the `gravi_scans_extended` view and `gravi_experiment_search` function on the server.

- Plate resume verifies size. `gravi_images` records `file_size_bytes` where `cyl_images` does
  not, so a file is skipped only when its size matches the database — a truncated file is
  re-fetched rather than treated as complete forever. When the recorded size is itself wrong the
  download still succeeds and the log carries a `note=`, so an object that will be re-fetched on
  every run is diagnosable instead of silently repeating.

- Progress shows the percentage to one decimal, the download rate, and an estimate of the time
  remaining. Failures that arrived since the last line are marked `(+N)`, so the marker
  disappearing means they have stopped, and the first failure says that re-running resumes.

- `~/.bloom/errors.log` records the traceback behind an unexpected failure. Written `0600`
  alongside the credentials, with the values of `--password` and `--anon-key` redacted and any
  credentials stripped out of `--api-url`/`--server` — the host is kept, since which server a
  command was pointed at is worth reading. Opened so that a symlink left at that path is
  refused rather than written through, which on a shared machine would otherwise let another
  local user choose the file a traceback lands in. Capped
  at 256KB: once past it the log is renamed to `errors.log.1` and a fresh one started, keeping
  the filled log whole rather than discarding half of it, and leaving nothing for a second
  `bloomctl` failing at the same moment to overwrite.

### Changed

- The download mechanism is now shared between scan methods rather than living inside the
  cylinder command: object fetching and retry, atomic writes, resume, bounded concurrency,
  disk-full handling, collision detection, progress and logging moved to `bloomctl/_download.py`
  and `bloomctl/_storage.py`. Queries, CSV columns, path layout and the per-scan loop stay with
  each method. The storage bucket is now a required argument rather than a default, so no
  command can read another's bucket. `cyl download`'s observable behaviour is unchanged apart
  from the genotype batching noted below.

- `cyl download` fetches genotypes in batches rather than as a single `in_()` query. An
  experiment with enough accessions built a request URL long enough for PostgREST to reject,
  failing the whole download; the batched form cannot. The output is identical.

- A download directory now records which scan method filled it, and a download from the other
  is refused instead of resuming into it. The two commands share the directory's layout but not
  its meaning — scan id 5 is a different row on each — so without this a `plate download` into a
  `cyl download` directory looked like the same selection and overwrote its log. Directories
  written before this release carry no method and still resume under `cyl download`.

- Both commands write the manifest before the CSV. A run killed between the two left a directory
  holding one method's CSV with no manifest and no `images/` — which the other command accepted,
  ending with `plates.csv` and `scans.csv` side by side under one stamp.

- `plate download`'s `--limit` warning no longer fires on the `--scan-id` path, which applies no
  cap, and no longer prints above `No scans matched` for `--limit 0`. Its wording now matches
  what it can distinguish: returning exactly `--limit` rows may mean the newest captures were
  dropped, or may be the whole experiment, and it says so rather than asserting the first.

- `cyl download` now uses the shared mechanism for the last four pieces it still duplicated —
  containment, object fetching, collision detection and the selector. Its download behaviour is
  unchanged, apart from the read-failure messages below; its tests pass unedited.

- A failed metadata read now names the read that failed — "Could not read this experiment's scans
  from Bloom", then the server's own sentence — rather than the server's sentence alone, which
  said nothing about what the command had been doing. It also exits without writing a traceback
  to the error log, which an expected server condition never warranted. Every read that ends the
  run goes through this on both commands, including the experiment-name search. The per-scan frame
  listing keeps its own handling — one unreadable scan must not end a run — and is reported in the
  download log as before.

- A message the server raised for a user to read is passed on as written, without that prefix. A
  PL/pgSQL `RAISE EXCEPTION` is someone's sentence, not a failed read: the search's own
  "search query too long (max 200 characters)" is the user's input to fix, and framing it as a
  read failure sends them to check the network instead. This applies to any such message from
  either command, where before only the name search on `plate` was exempt.

- An error the server sends without any wording no longer reaches the terminal or the download log
  as its own raw body. The body carries `hint` and `details`, which is where PostgREST puts the
  connection string and the failing statement, and `download_log.txt` is the file we ask people to
  send us. Such a failure now reads `Bloom rejected the request (code 42501)`.

- `plate download`'s retry hint names captures rather than frames, so a failing run no longer
  prints `1/3 captures` immediately above a sentence about frames.

- `cyl download` creates only the last directory of the output path, and fails if the parent
  is missing. It used to build the whole chain, so `cyl download /Volumes/LabDrive/run3` with
  the drive unmounted created that path on the boot disk and filled it with an experiment that
  was meant to go on the drive.

### Fixed

- `bloomctl cyl batch-ingest-result`'s envelope discovery is now scoped to a `run_manifest.json`
  in `envelopes_dir` when one is present: only the `.result.json` files it lists are ingested
  (a leftover file from a stale or concurrently-staging run is excluded, not silently
  re-ingested), and a manifest-declared `scan_key` with no matching file is reported as a batch
  failure rather than a silent gap. With no manifest present, discovery is unchanged (#678).

- Installing with `--pre` / `--prerelease=allow` produced a build where no command ran. Those
  flags are not specific to `bloomctl` — they let every dependency install an unfinished
  version too, which pulled `httpx 1.0.dev3` (no `Timeout`/`HTTPError`, which postgrest
  imports) and `supabase 3.0.0a1` (no `create_client`). Install by exact version instead —
  `uv tool install "bloomctl==0.1.0a5"` — which needs no flag; `httpx` and `supabase` are
  also capped so the same versions cannot be selected once they ship as stable releases.

- A full disk ended in a traceback with no summary. The counts are now printed before the log
  is written, the log is written atomically so a failed write leaves the previous one intact,
  and the error names the disk as the cause.

- `scans.csv` is written atomically too. It is rewritten on every run, including a re-run that
  resumes, and opening it for writing emptied it before the first row was written — so a full
  disk destroyed the previous run's metadata instead of leaving it in place.

- A download that runs into a filled quota now stops, as one that fills the disk already did.
  Shared lab storage is usually quota-limited, where the kernel reports `EDQUOT` and never
  `ENOSPC`, so such a run kept pulling every remaining frame off the server and discarding it.

- `cyl download` checks the output directory is writable before signing in, rather than
  failing after every metadata query has run.

- A run that stops for want of space no longer reports the frames it had already fetched as
  missing. It tested "has the disk filled?" before "is this frame already here?", so a resumed
  run that ran out of space partway listed every remaining frame as `FAIL` — including the
  ones sitting complete on disk — in the log we ask people to send us.

- The sweep for temp files left by a killed run now covers the whole output directory.
  `scans.csv` and `download_log.txt` are written atomically too and leave their temp file
  beside themselves, where a sweep of `images/` alone never reached it. It takes only temps
  left untouched for an hour: a temp cannot be told from a live one by name, and the sweep
  runs at the start of every download, so a second run started into the same directory used
  to delete the first one's in-flight writes and fail its renames.

- A failed write names the file that was asked for. It reported the temp file it writes
  through, so a full disk pointed at a `.dl-*.tmp` the user never chose and which had already
  been deleted — on screen, and in the `error=` field of every `FAIL` line in the download log.

- A disk that fills while `scans.csv` or the manifest is being written now says so and what to
  do about it, rather than ending the run as an unhandled error. The output directory is
  probed before the metadata queries run, but the disk can fill in the time between.

- Failures that no command anticipated are reported as one line rather than a stack trace.

## [0.1.0a4] - 2026-08-06

### Fixed

- `cyl download` no longer fails the rest of a long run once the login's token is refreshed.
  A large experiment would download for about an hour and then fail every remaining frame with
  a 404 `Bucket not found` — a message that reads like missing data (one report: 36,481 frames
  downloaded, then 23,855 consecutive failures). The cause was not the session expiring:
  `supabase-py` refreshes the token on its own timer. The cause was resolving the storage
  bucket handle **once** and reusing it for the whole run — a bucket handle captures the
  auth header when it is created, so the cached one kept presenting the token it was born
  with while the client refreshed around it. The handle is now resolved per download, which
  costs nothing and picks the new token up. A request that still fails for an expired or
  transient reason is retried once; a genuinely missing object fails immediately rather than
  doubling the request count across an experiment. When a request does fail for good, the
  error names a possible expired session instead of claiming the bucket is missing.
- `cyl download` refuses to start when two frames would be written to the same file. Frame
  paths are built from `wave_number`/`plant_age_days`/`date_scanned`/`qr_code`/`frame_number`,
  all of which are nullable — and Postgres unique constraints do not collide NULLs — so two
  rows could map to one filename. The second frame was silently never fetched and reported as
  already present. `cyl download-for-predict` already guarded this on the same data.
- Frame paths built from database fields can no longer escape the output directory (a value
  containing `../`, or an absolute `frame_number`, previously steered the write elsewhere).
- Downloaded frames are written `0644` again rather than `0600`, so they stay readable to
  collaborators on a shared directory alongside `scans.csv`.
- `download_log.txt` now reports a scan whose frame list could not be fetched as `UNLISTED`,
  in its proper scan position, and counts it separately — it used to appear as a single
  failed frame at the bottom of the log, understating how much data was actually missing.
- A run sweeps `.dl-*.tmp` files left behind by a previously killed run.

### Added

- `cyl download` downloads frames **concurrently** instead of one at a time, which is the
  difference between a large cylinder experiment taking hours and taking a fraction of that.
  The per-frame Storage round-trips are I/O-bound, so they overlap well across a thread pool.
  `-n`/`--workers` sets the width (default 8, range 1-64; `1` restores the old sequential
  behaviour). The ceiling is enforced in `download_images()` as well as at the flag, so no
  caller can spawn an unbounded pool, and work is submitted in a bounded window so a
  400k-frame experiment doesn't queue every task up front. Results keep scan/frame order, so
  `download_log.txt` stays deterministic regardless of how the pool interleaves the work.
- `cyl download` reports progress while it runs (`12,480/413,926 frames (3%)`, about every five
  seconds, on stderr). A large experiment takes hours, and it used to print one line and then go
  quiet, so there was no way to tell a working run from a stuck one.
- `cyl download` is resumable: a frame already written to the output directory is kept and
  reported as `already on disk` (logged as `SKIP`), so re-running the same command after any
  interruption — a failed run, a killed process, a network drop — fetches only what is still
  missing instead of restarting from zero. Frames are written atomically, so a crash
  mid-write can't leave a truncated file for a later run to mistake for complete. To fetch an
  experiment afresh, download it into a new directory.

  A download records which selection it fetched, so re-running the same command resumes it and
  downloading a different selection into the same directory is refused — two selections in one
  tree would leave `scans.csv` describing only the newer one. Use a directory per selection.

  **Note for output directories written by 0.1.0a3 or earlier**: those releases wrote frames
  non-atomically, so an interrupted run could leave a truncated file behind. Resume treats any
  non-empty file as complete, so download the experiment again into a new directory.

## [0.1.0a3] - 2026-08-04

### Changed

- Docs: `README.md` and the PyPI landing page (`README.pypi.md`) reworked for usability —
  a **Quickstart**, a **Common conventions** section (profiles, `--output`, interactive menus,
  read/write roles), a full **`cyl download`** section (incl. `--experiment-name`), and a
  **"Finding what to download"** walkthrough with real examples for the read commands.
- `cyl datasets list` now takes `--output [csv|json]` (with `--json` kept as an alias for
  `--output json`) — the standard machine-output selector, adding CSV export to the
  `0.1.0a2` command. `datasets get` keeps `--json` (it returns a single object with a
  nested traits array, which CSV can't represent); `datasets create` is unaffected.

### Added

- `bloomctl cyl download` can select the experiment by name:
  `--experiment-name "<text>"` resolves a single experiment by a case-insensitive substring
  match on its name, then downloads it; `--species` narrows an ambiguous name. The match runs
  server-side via the new `cyl_experiment_search` RPC (a `SECURITY INVOKER` function
  taking the query as a bound parameter, trigram-indexed so it scales), so the CLI
  never fetches the whole table and the query can't alter the SQL. The typed
  `--experiment-id` / `--scan-id` paths are unchanged. An ambiguous name lists the
  candidate experiments (id · name · species · created) and exits without
  downloading, so a pipeline never fetches a guessed experiment.
- `bloomctl cyl accessions list` / `sample-counts` — new commands (no `0.1.0a2`
  equivalent), reading the server-side `cyl_experiment_accessions` /
  `cyl_accession_sample_counts` views. `accessions list` lists the accessions used in an
  experiment — `--experiment-id N` (scriptable) or an experiment menu when it is omitted
  (hybrid). `accessions sample-counts` shows the plant count per accession per species —
  `--species NAME` filters directly (scriptable) or `--species-menu` picks from a numbered
  menu of species that have accessions (0 = All); the two are mutually exclusive, and
  omitting both means all species. Both support `--output csv|json`; menus write to stderr
  so `--output` on stdout stays machine-clean.
- `bloomctl cyl qc list-sets` — new command (no `0.1.0a2` equivalent). List cylinder QC
  sets (name, species, experiment, QC-code count) for live experiments (`--include-deleted`
  also shows sets on soft-deleted experiments), sorted by species then experiment.
  `--output csv|json` for machine-readable output.
- `bloomctl cyl datasets list` gains a `--experiment` menu flag: pick an experiment
  that has datasets (0 = All) from a numbered menu. `--experiment-id N` stays for
  scripts, and `datasets list` with neither still lists all datasets. Menu on stderr.
- `bloomctl cyl experiments list` gains **species selection** and **output formats**.
  `--species NAME` filters to a species by common name (scriptable), and `--species-menu`
  picks one from a numbered menu ("All species" + one per species that has experiments;
  needs a terminal); the two are mutually exclusive and omitting both lists all species.
  This follows the standard species selector — `--species` is always a typed value and
  `--species-menu` is always the picker, matching `accessions sample-counts` (and the
  typed `--species` on `download --experiment-name`). `--output csv|json` (default is the
  table; `--json` is an alias for `--output json`) makes it easy to pull an `experiment_id`
  for `cyl download`, and `--limit` caps the fetch so the query is never unbounded (and
  warns on stderr when the cap is hit, since the newest experiments are dropped first).
- `bloomctl cyl batch-download-for-predict <out_dir>` — stage a batch of cylinder
  scans in one invocation. Reads scan_ids from `--scan-ids-file` (a JSON array,
  path or `-` for stdin) or `--scan-ids 1,2,3` (comma-separated, mutually
  exclusive with `--scan-ids-file`); stages each into the same nested
  `out_dir/{scan_key}/` layout `cyl download-for-predict` writes for one scan.
  Isolates per-scan failures (one bad scan doesn't abort the batch) and skips a
  scan whose stage directory already has a valid sidecar (resume). Supports
  `--json` for a machine-readable per-scan report; exits non-zero if any scan
  failed, zero on empty input or all ok/skipped. For the A4 per-batch pipeline's
  `download-all` stage (#529).
- `bloomctl cyl batch-ingest-result <envelopes_dir>` — write back a batch of
  per-scan `ResultEnvelope`s in one invocation. Ingests every
  `{scan_key}.result.json` file directly under `envelopes_dir` (the flat layout
  `trait_extractor.extract_batch`'s output produces) via the same
  validation + RPC path as `cyl ingest-result`. Isolates per-envelope failures
  (one bad envelope doesn't abort the batch); a no-op re-delivery is reported
  distinctly from a real failure. Accepts an optional `--predictions-dir`
  (predict's own nested batch output root) to construct and upload blobs per
  envelope, reusing `cyl ingest-result --predictions-dir`'s logic unchanged.
  Supports `--json`; exits non-zero if any envelope failed, zero on empty input
  or all ok/skipped. For the A4 per-batch pipeline's `write-back` stage (#529).

### Fixed

- `build_sidecar()` (shared by `cyl download-for-predict` and
  `cyl batch-download-for-predict`) now writes `image_ids` as `str`, matching
  the `image_ids: list[str]` shape `sleap_roots_contracts.InputRef` and, in
  turn, `trait_extractor`'s `ScanMetadata` require. Previously wrote raw ints
  straight from the DB row, so every real predict→traits run failed
  `ScanMetadata` validation 100% of the time — masked until now because prior
  tests only ever fed hand-authored fixture sidecars with correct string ids,
  never a real `bloomctl`-produced one. `image_ids`/`images_checksum` are now
  constructed via `InputRef` itself rather than a bare dict, so Pydantic
  catches this class of type mismatch at construction time going forward.
  `scan_is_already_staged()` (the `batch-download-for-predict` resume/skip
  check) now also rejects a sidecar whose `image_ids` aren't all `str`, so a
  scan staged by the pre-fix `build_sidecar()` gets re-staged with corrected
  ids instead of being skipped forever (#555).

## [0.1.0a2] - 2026-07-23

### Changed

- Commands are now grouped by data type: `bloomctl download` moved under the
  `cyl` group as `bloomctl cyl download` (both cylinder commands now live in
  `bloomctl.cyl`, one file per command), matching the legacy CLI's layout (#433).

### Added

- `bloomctl cyl datasets list` / `get` / `create` — list cylinder trait datasets (with
  `--experiment-id` filter and `--json` output), show one dataset's details plus its
  unique traits (`get <name>`, via the `cyl_dataset_trait_names` view), and create one
  via the `create_cyl_dataset` RPC (`--qc-set-name`,
  `--timepoints`). Ports the legacy `cyl datasets` commands (`list`/`create`) and adds `get`.
- `bloomctl cyl experiments list` — list cylinder experiments (species, name, id),
  sorted by species then name, with `--json` output. Ports the legacy
  `cyl experiments list` command.
- `bloomctl cyl ingest-result <envelope>` — write a per-scan `ResultEnvelope`
  back to Bloom via the `insert_cyl_result_envelope` RPC. Reads from a path or
  stdin (`-`), validates against `sleap-roots-contracts`, sends the original JSON
  (preserving the producer's `idempotency_key`), reports the first-writer-wins
  no-op distinctly from an error, maps RPC validation failures to actionable
  messages, and supports `--json` output (#397).
- `bloomctl cyl ingest-result --predictions-dir DIR` — construct and upload the
  envelope's `blobs`: reads predict's `{scan_key}.predictions.json`
  (`PredictionArtifact`/`PredictionManifest`, promoted into
  `sleap-roots-contracts` v0.1.0a5 for this), verifies each `.slp`'s checksum,
  uploads to the new `cyl-intermediates` storage bucket (idempotent per-blob;
  fails fast before any upload or RPC call on a missing/malformed manifest,
  missing file, checksum mismatch, or conflicting existing blob). Bumped the
  `sleap-roots-contracts` floor to `>=0.1.0a5` (#407).
- `bloomctl cyl download-for-predict <scan-id> <out>` — stage one cylinder scan
  into the layout `sleap_roots_predict.discover_scans` expects (frames beside a
  `scan_metadata.json` sidecar authored from live DB metadata), for A4 per-scan
  pipeline stage-in. Distinct from `cyl download`'s legacy `images/Wave{n}/…` +
  `scans.csv` layout (#411).
- `bloomcli/Dockerfile` + GHCR publishing — `bloomctl` is now built as a
  container image from monorepo source and published to
  `ghcr.io/salk-harnessing-plants-initiative/bloomctl` (`sha-<short>` on every
  `staging` push, `staging` mutable tag, a matching version tag per GitHub
  Release). PR-time Dockerfile validation + CVE scanning ride
  `pr-checks.yml`'s existing `docker-build` job; the publishing workflow
  itself is push-only.

## [0.1.0a1] - 2026-06-30

### Added

- Initial pre-release of the Python `bloomctl`, successor to the Node
  `@salk-hpi/bloom-cli` (#347).
- `bloomctl login` — bootstraps client config from the Bloom server
  `/api/client-info` endpoint and authenticates, storing credentials per profile.
- Credential management (`--profile`, `--server`, `--api-url`, `--anon-key`).
