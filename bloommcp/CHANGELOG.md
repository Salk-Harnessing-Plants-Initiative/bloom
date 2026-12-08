# Changelog

All notable changes to `bloommcp` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [PEP 440](https://peps.python.org/pep-0440/) versioning
(pre-releases are published to PyPI as `aN`/`bN`/`rcN`).

## [Unreleased]

### Added

- `bloom_data_genome_variants`: a genome version's variants (from a VCF loaded with
  `bloomctl genome variants upload`) in a region of up to 100 kb or a gene with flanks, with
  allele counts and frequencies across the set's samples and, for up to 50 sample or
  accession names, their genotypes; at most 500 variants, the rest counted. Answers name the
  set, its citation and DOI, and what its upload filters left out. Only the VCF pieces holding
  the asked contig are fetched into the genome cache, checked against their SHA-256.
  `query_table` reads `genome_variant_sets` and `genome_variant_samples`.

- `bloom_data_gene_orthologs`: a gene's orthologs (its orthogroup in `genes`) placed in each
  Bloom genome with a browser build, with position, browser link, and protein identity and
  query and target coverage against the query (Biopython global alignment, BLOSUM62);
  orthologs in genomes left out by `genomes` are listed by genome, and those in no Bloom
  genome by species. `gene_sequence` and `gene_annotation` answers name each gene's
  orthogroup and its genes by species, and still answer if that read fails.

- `query_table` reads `genome_browser_builds` and `genome_browser_genes` (each ready genome
  build's gene positions), paged by build and gene, searchable by gene id or name.

- Genome tools, reading each genome's browser build from a local copy checked against its
  SHA-256 (`BLOOMMCP_GENOME_CACHE`, capped at 10 GB): `bloom_data_genome_region` (sequence up to
  50 kb and the features in a region, or the contigs), `bloom_data_gene_sequence` (genomic, CDS,
  protein or promoter, on the gene's strand; a transcript id gives that transcript) and
  `bloom_data_gene_annotation` (GO, KEGG and MapMan terms with names for up to 50 genes, by gene
  id, name or transcript id).

- `bloom_data_read_json`: a value, or a page of keys, from a JSON result file named by its
  table row (to start, genome annotation builds); values over 100,000 characters are described.

- `bloom_data_scrna_gene_cells`: one gene's expressing cells in an scRNA dataset, highest value
  first, with each cell's cell type, genotype, replicate and UMAP position, in pages.

- Salk connector: with `BLOOMMCP_TUNNEL_SECRET` set, a request from Caddy's tunnel entrance is
  admitted for the Bloom account matching the `email` in AIRC's verified JWT, and usage is recorded under
  that account. Startup fails on a secret under 32 characters, or without `BLOOMMCP_API_KEY`
  or the JWT's keys URL, issuer and audience.
  A refused POST gets a JSON-RPC error carrying the reason, so MCP clients can show it.

### Removed

- The public route at `https://bloom.salk.edu/bloommcp` (and staging's `/bloommcp`). bloommcp is
  reached only through the Salk connector now. If you added it to Claude Code, remove it with
  `claude mcp remove bloommcp-prod` (or `bloommcp-staging`) and use the Salk connector instead.
- bloommcp's own Bloom login: it no longer accepts a Bloom OAuth access token or serves the
  OAuth discovery document, and `BLOOMMCP_PUBLIC_URL` (now local mode only),
  `BLOOMMCP_OAUTH_AUTHORIZATION_SERVER` and `BLOOMMCP_OAUTH_JWKS_URI` no longer configure a login.
  Usage is recorded from `X-Bloom-Identity` or the Salk connector only.

## [0.1.0a1] - 2026-09-02

### Added

- First PyPI-publishable pre-release. Packaging mechanics (`pyproject.toml` metadata,
  `[build-system]`, the `bloom-mcp` entry point, Docker mode, and the CI wheel-build/import
  smoke test) were already in place; this release adds `bloom_mcp.__version__` and a
  `bloom-mcp --version`/`-V` flag, this changelog, and the release pipeline
  (`version-bloommcp.yml` / `release-bloommcp.yml`) that publishes it (#663).
