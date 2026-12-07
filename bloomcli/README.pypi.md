# bloomctl

Command-line tool for the **Bloom Database** (Salk Harnessing Plants Initiative): log in and access data from Bloom, spanning cylinder experiments, plate scanners and expression data.

| I want to…                                   | Go to                          |
| -------------------------------------------- | ------------------------------ |
| Install bloomctl                             | **1. Install**                 |
| Sign in                                      | **2. Log in**                  |
| Download cylinder scans and images           | **3. Cylinder experiments**    |
| Download plate (GraviScan) images            | **4. Plate experiments**       |
| Upload or download single-cell `.h5ad` files | **5. Single-cell data**        |
| Store or fetch a reference genome            | **6. Reference genomes**       |
| Run bloomctl inside a pipeline               | **7. Pipelines and containers** |

---

## 1. Install

Releases are still pre-releases (`0.1.0aN`), so install by **asking for the version by name**:

```bash
uv tool install "bloomctl==0.1.0a14"   # isolated CLI tool (recommended)
uvx bloomctl@0.1.0a14 --help           # one-off, no install
pip install "bloomctl==0.1.0a14"       # into the active environment
```

Check it worked:

```bash
bloomctl --version
```

> **Don't add `--pre` or `--prerelease=allow`.** Those flags aren't specific to `bloomctl` —
> they let *every* dependency install an unfinished dev version too.

---

## 2. Log in

Do this once. It asks for your Bloom email and password and saves them to `~/.bloom`.

```bash
bloomctl login
```

This logs you in to the Bloom database.

- Browsing and downloading work for any account. Commands marked *(needs write access)* need an
  account that has been given write access.

<sub>Note for Bloom team developers using the CLI with staging: see **For developers (Bloom team)** below.</sub>

---

## 3. Cylinder experiments

In the examples below, we're downloading the experiment with **experiment ID 42**, named
"drought 2024".

### Quickstart

```bash
# Find an experiment: pick a species from a menu, note its id
bloomctl cyl experiments list --species-menu

# Download it, by id or just by name
bloomctl cyl download ./cyl_output --experiment-id 42
bloomctl cyl download ./cyl_output --experiment-name "drought 2024"
```

`./cyl_output` is the **output folder**: where the files are saved. Pick any name; it is created
if it doesn't exist. This writes `./cyl_output/scans.csv` (one row per scan) and the per-frame images.

### Before a big download

Check what's in the experiment first:

```bash
bloomctl cyl accessions list --experiment-id 42          # which accessions are in it
bloomctl cyl waves list --experiment-id 42               # which waves, and scans per wave
bloomctl cyl accessions sample-counts --species-menu     # plant count per accession, all experiments
bloomctl cyl datasets list --experiment-id 42            # trait datasets already built
bloomctl cyl download ./cyl_output --experiment-id 42 --meta-only   # scans.csv only, no images
```

### Tips

- **Speed.** Downloads fetch 8 frames at a time. On a fast connection, raise it with
  `--workers 16` (up to 64). If frames start failing because the server is refusing requests,
  use a *lower* number, not a higher one.
- **If a download stops part-way, run the same command again.** It keeps what is already on disk
  and fetches only what is missing. Use one output folder per selection (an experiment plus any filters).

### The download log

Every `cyl download` writes `download_log.txt` next to `scans.csv`: one line per frame and a
summary at the bottom. It is the file to send us if something looks wrong.

```
OK   scan=1 frame=0 cyl-images/0.png
SKIP scan=1 frame=1 cyl-images/1.png
FAIL scan=1 frame=3 cyl-images/3.png  error=ReadTimeout: timed out
UNLISTED scan=5 (frame count unknown)  error=...
NOFRAMES scan=7 (no images recorded for this scan)

Summary: 2/3 frames present (1 downloaded this run, 1 already on disk), 1 failed, 1 scan(s) could not be listed (frames unknown), 1 scan(s) have no images
```

| Status     | What it means                                                                  |
| ---------- | ------------------------------------------------------------------------------ |
| `OK`       | Downloaded during this run                                                     |
| `SKIP`     | Already on disk, so not fetched again. A log full of these is a resumed run.   |
| `FAIL`     | This frame is missing; `error=` says why                                       |
| `UNLISTED` | The scan's frame list couldn't be fetched, so an **unknown** number is missing |
| `NOFRAMES` | The scan has no images in Bloom. Nothing to download; not a failure.           |

**Watch for `UNLISTED`.** A `FAIL` is one missing frame, but an `UNLISTED` scan means we don't
know how many of its frames are missing, so they aren't in the "present" count at all. Check the
summary's "could not be listed" number, not just "frames present". Re-running picks up both. If
the run stopped early (for example, the disk filled up), the summary line ends with the reason.

### Cylinder commands

| Command                          | What it does                                                                          |
| -------------------------------- | ------------------------------------------------------------------------------------- |
| `cyl experiments list`           | List experiments (species · name · id); filter with `--species NAME` or `--species-menu` |
| `cyl accessions list`            | Accessions in an experiment (`--experiment-id`, or pick from a menu)                  |
| `cyl waves list`                 | Waves in an experiment with scan counts (`--experiment-id` or `--experiment-name`); a wave with no number can't be downloaded    |
| `cyl accessions sample-counts`   | Plant count per accession/species (`--species NAME`, or `--species-menu`)             |
| `cyl datasets list` / `get`      | List trait datasets (`--experiment` menu) / show one dataset's traits                 |
| `cyl datasets create`            | Create a trait dataset *(needs write access)*                                         |
| `cyl qc list-sets`               | List cylinder QC sets                                                                 |
| `cyl download <dir>`             | Download `scans.csv` + images. Select by `--experiment-id`, `--scan-id` or `--experiment-name`; one wave with `--wave-number` |

---

## 4. Plate experiments

Plate (GraviScan) experiments work the same way, with `plate` in place of `cyl`.

In the examples below, we're downloading the plate experiment with **experiment ID 12**, named
"gravitropism". `PLATE-001` and wave `3` stand for one plate and one wave in that experiment.

### Quickstart

```bash
# Download a whole plate experiment, by id or just by name
bloomctl plate download ./plate_output --experiment-id 12
bloomctl plate download ./plate_output --experiment-name "gravitropism" --species Arabidopsis
```

`./plate_output` is the **output folder**: where the files are saved. Pick any name; it is
created if it doesn't exist. This writes `./plate_output/plates.csv` and `plate_sections.csv`
(metadata) and the plate images.

### Download only part of an experiment

```bash
bloomctl plate download ./plate_output_plate001 --experiment-id 12 --plate-id PLATE-001   # one plate
bloomctl plate download ./plate_output_wave3    --experiment-id 12 --wave-number 3        # one wave
bloomctl plate download ./plate_output          --experiment-id 12 --meta-only            # csv only, no images
```

Each selection needs its **own output folder**. A folder remembers what it holds, so asking for a
different selection into it is refused. Re-running the same command in the same folder resumes.

### Tips

- **Start with `--meta-only`.** A plate session captures one image per plate per cycle, so a
  multi-day experiment is thousands of files. The metadata shows what you're about to pull.
- **`--limit N`** fetches at most N scans, to look at a sample. It isn't a way to export an
  experiment in parts, so give a sample and a full download separate output folders.
- **`--workers`** raises the download speed, as for cylinders.
- **Resuming** works as for cylinders, and a little better: plate images record their size, so a
  file cut short by a dropped connection is fetched again instead of being treated as complete.

### Plate commands

| Command                | What it does                                                                         |
| ---------------------- | ------------------------------------------------------------------------------------ |
| `plate download <dir>` | Download `plates.csv` + `plate_sections.csv` + images. Same selectors as `cyl download`, narrowed with `--plate-id` or `--wave-number` |

---

## 5. Single-cell data

A single-cell dataset's whole AnnData file (`.h5ad`) is stored in Bloom, named by the SHA-256 of
the uncompressed file, so the same file uploaded twice is stored once.

In the examples below, `my_dataset.h5ad` is a file on your computer, and **"My dataset"** is the
name of a dataset already in Bloom.

### Quickstart

```bash
bloomctl scrna hdf5 upload my_dataset.h5ad --name "My dataset" \
  --species Arabidopsis --annotation cell_type --create   # needs write access
bloomctl scrna hdf5 download "My dataset"          # by name, id, or --checksum
bloomctl scrna hdf5 list                           # what storage holds
bloomctl scrna hdf5 list --file my_dataset.h5ad    # is this file already stored?
```

- `upload` stores the file and loads it as a dataset: its cells, with their UMAP positions, and
  each gene's counts, so the explorer can colour the map by any gene. It checks everything
  first, shows what the file holds and what the load will do, and asks (`--yes` skips the
  question; `--dry-run` runs every check and stops). `--create` registers a new dataset;
  without it an unknown name is refused. If it's interrupted, run the same command again and
  it resumes.
- The file needs a UMAP in `obsm['X_umap']` (or name it with `--umap-key`), a sample per cell
  in `obs['sample']` (or name the column with `--sample-column`), and an `uns['normalization']`
  block saying how `X` was made, e.g. `transform: log1p`, `scaling: library_size`,
  `target_sum: 10000`.
- `--de-key KEY` also loads a one-vs-rest differential expression from `uns[KEY]` (scanpy's
  `rank_genes_groups`, each `--annotation` cluster against the rest), which fills each
  cluster's marker genes in the explorer.
- `--origin hpi|public` (with `--accession`, `--citation`) records where the data came from,
  shown as "Public" or "HPI" on the dataset; `public` needs an accession or citation.
- `download` writes the file only once its fingerprint matches. `--sample LIBRARY` writes only
  that library's cells, with the whole dataset's clusters and UMAP (the neighbour graph is
  removed).

### Single-cell commands

| Command                    | What it does                                                                           |
| -------------------------- | -------------------------------------------------------------------------------------- |
| `scrna hdf5 upload <file>` | Store a dataset's `.h5ad` and load its cells and gene counts, after checking both *(needs write access)* |
| `scrna hdf5 download <ds>` | Fetch a dataset's `.h5ad` by name, id or `--checksum`, checked against its fingerprint |
| `scrna hdf5 list [search]` | The dataset files storage holds; `--file` says whether a local file is stored          |

---

## 6. Reference genomes

Reference genomes for the Cell Ranger workflow are kept in Bloom with numbered versions. Each
version is one FASTA and one GTF, with their SHA-256 and size recorded. A version's files never
change; a different FASTA or GTF is a new version.

In the examples below, **`tair10_araport11`** is the genome's name.

### Quickstart

```bash
# Store a new genome (any signed-in member); --species is required the first time
bloomctl genome upload tair10_araport11 --fasta TAIR10.fa --gtf Araport11.gtf \
  --species Arabidopsis --assembly TAIR10 --annotation Araport11
# → tair10_araport11 v1: ready

bloomctl genome list                                         # every genome, version and status
bloomctl genome download tair10_araport11 --to ref/          # newest ready version
bloomctl genome download tair10_araport11.v1 --to ref/ --unzip   # a named version, unzipped
```

- **Names:** lowercase letters, digits, `.`, `_`, `-`; can't end in `.vN`.
- **Upload** checks the files first; uploading again makes the next version (writers only).
- **Only `ready` versions** can be downloaded.
- **Download** checks each file against Bloom's record; `--unzip` gives `genome.fa` and `genes.gtf`.
- **Index** a ready version for the genome browser with `bloomctl genome index tair10_araport11.v1`
  (needs `pip install "bloomctl[genome-index]==0.1.0a20"`).
- **Exit codes:** `3` not available or doesn't match (don't retry); `1` network error (retry).

### Genome commands

| Command                          | What it does                                                                 |
| -------------------------------- | ---------------------------------------------------------------------------- |
| `genome upload <name>`           | Store a FASTA and GTF as the genome's next version *(any member: a new genome; a writer: any)* |
| `genome list`                    | Every genome with its species, versions and each version's status            |
| `genome download <name>[.vN]`    | Fetch a ready version's files, checked; `--unzip`, `--version-file` to record the version |

---

## 7. Pipelines and containers

These commands are for automated pipelines (stage-in and write-back), not everyday use:

| Command                                                   | What it does                                                   |
| --------------------------------------------------------- | -------------------------------------------------------------- |
| `cyl download-for-predict` / `batch-download-for-predict` | Stage scan(s) into the predict-ready layout                    |
| `cyl ingest-result` / `batch-ingest-result`               | Write per-scan pipeline results back to Bloom *(needs write access)* |

The same CLI is published as a container image. In the example below, `path/to/scan.result.json`
is the result file the pipeline produced for one scan:

```bash
docker run --rm ghcr.io/salk-harnessing-plants-initiative/bloomctl:staging \
  cyl ingest-result path/to/scan.result.json
```

Tags: `:staging` (latest staging build) · `:<version>` (matches the PyPI release of the same
name) · `:sha-<git-sha>` (one per commit, never changes). Build details are in the
[repo docs](https://github.com/Salk-Harnessing-Plants-Initiative/bloom/tree/main/bloomcli#container-image).

---

## Good to know

- **Help on any command:** `bloomctl <command> --help`.
- **Machine-readable output:** the `list` commands take `--output csv` or `--output json`.
- **Choosing a species:** `--species NAME` types it (good for scripts); `--species-menu` picks
  from a menu. Use one or the other.
- **Menus need a terminal.** In a pipe or CI job, menus stop rather than guess. For scripts, pass
  the id or name directly and use `--output json`.

## For developers (Bloom team)

Staging is for the Bloom team only. To log in to staging, use:

```bash
bloomctl login --server https://staging.bloom.salk.edu -p staging
```

Then add `-p staging` to each command. Staging has its own accounts; reach out to a Bloom admin
to get one.

## Documentation

Full docs, with per-command detail and access roles, are in the
[project repository](https://github.com/Salk-Harnessing-Plants-Initiative/bloom/tree/main/bloomcli).
