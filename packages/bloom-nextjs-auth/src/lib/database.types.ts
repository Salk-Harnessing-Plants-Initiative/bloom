export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  graphql_public: {
    Tables: {
      [_ in never]: never
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      graphql: {
        Args: {
          extensions?: Json
          operationName?: string
          query?: string
          variables?: Json
        }
        Returns: Json
      }
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
  public: {
    Tables: {
      accessions: {
        Row: {
          created_at: string
          id: number
          name: string
        }
        Insert: {
          created_at?: string
          id?: number
          name: string
        }
        Update: {
          created_at?: string
          id?: number
          name?: string
        }
        Relationships: []
      }
      arabidopsis_accessions: {
        Row: {
          common_name: string
          created_at: string
          external_id: string
          id: number
          id_source: string
          is_reference: boolean
          notes: string | null
        }
        Insert: {
          common_name: string
          created_at?: string
          external_id: string
          id?: number
          id_source: string
          is_reference?: boolean
          notes?: string | null
        }
        Update: {
          common_name?: string
          created_at?: string
          external_id?: string
          id?: number
          id_source?: string
          is_reference?: boolean
          notes?: string | null
        }
        Relationships: []
      }
      assemblies: {
        Row: {
          accession_name: string | null
          archive_link: string
          external_link: string | null
          external_version: string | null
          hpi_assembly: string | null
          hpi_reference_id: string | null
          id: number
          origin: string | null
          prefix: string | null
          species_id: number | null
          version: number | null
        }
        Insert: {
          accession_name?: string | null
          archive_link: string
          external_link?: string | null
          external_version?: string | null
          hpi_assembly?: string | null
          hpi_reference_id?: string | null
          id?: number
          origin?: string | null
          prefix?: string | null
          species_id?: number | null
          version?: number | null
        }
        Update: {
          accession_name?: string | null
          archive_link?: string
          external_link?: string | null
          external_version?: string | null
          hpi_assembly?: string | null
          hpi_reference_id?: string | null
          id?: number
          origin?: string | null
          prefix?: string | null
          species_id?: number | null
          version?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "assemblies_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      bloommcp_usage: {
        Row: {
          first_seen: string
          identity: string
          last_action: string | null
          last_seen: string
          request_count: number
        }
        Insert: {
          first_seen?: string
          identity: string
          last_action?: string | null
          last_seen?: string
          request_count?: number
        }
        Update: {
          first_seen?: string
          identity?: string
          last_action?: string | null
          last_seen?: string
          request_count?: number
        }
        Relationships: []
      }
      chat_threads: {
        Row: {
          created_at: string
          created_by: string | null
          deleted_at: string | null
          id: string
          thread_id: string
          title: string | null
          updated_at: string
          user_id: string
        }
        Insert: {
          created_at?: string
          created_by?: string | null
          deleted_at?: string | null
          id?: string
          thread_id: string
          title?: string | null
          updated_at?: string
          user_id: string
        }
        Update: {
          created_at?: string
          created_by?: string | null
          deleted_at?: string | null
          id?: string
          thread_id?: string
          title?: string | null
          updated_at?: string
          user_id?: string
        }
        Relationships: []
      }
      cyl_camera_settings: {
        Row: {
          id: string
          scanner_brightness: number
          scanner_contrast: number
          scanner_exposure_time: number
          scanner_gain: number
          scanner_gamma: number
          scanner_num_frames: number | null
          scanner_seconds_per_rot: number
        }
        Insert: {
          id?: string
          scanner_brightness: number
          scanner_contrast: number
          scanner_exposure_time: number
          scanner_gain: number
          scanner_gamma: number
          scanner_num_frames?: number | null
          scanner_seconds_per_rot: number
        }
        Update: {
          id?: string
          scanner_brightness?: number
          scanner_contrast?: number
          scanner_exposure_time?: number
          scanner_gain?: number
          scanner_gamma?: number
          scanner_num_frames?: number | null
          scanner_seconds_per_rot?: number
        }
        Relationships: []
      }
      cyl_dataset_traits: {
        Row: {
          dataset_id: number
          trait_id: number
        }
        Insert: {
          dataset_id: number
          trait_id: number
        }
        Update: {
          dataset_id?: number
          trait_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_dataset_traits_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "cyl_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_dataset_traits_trait_id_fkey"
            columns: ["trait_id"]
            isOneToOne: false
            referencedRelation: "cyl_scan_traits"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_datasets: {
        Row: {
          created_at: string
          cyl_qc_set_id: number | null
          experiment_id: number | null
          id: number
          name: string
          recipe_key: string | null
          timepoints: Json | null
          trait_source_id: number | null
        }
        Insert: {
          created_at?: string
          cyl_qc_set_id?: number | null
          experiment_id?: number | null
          id?: number
          name: string
          recipe_key?: string | null
          timepoints?: Json | null
          trait_source_id?: number | null
        }
        Update: {
          created_at?: string
          cyl_qc_set_id?: number | null
          experiment_id?: number | null
          id?: number
          name?: string
          recipe_key?: string | null
          timepoints?: Json | null
          trait_source_id?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_datasets_cyl_qc_set_id_fkey"
            columns: ["cyl_qc_set_id"]
            isOneToOne: false
            referencedRelation: "cyl_qc_sets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_datasets_trait_source_id_fkey"
            columns: ["trait_source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_experiment_trait_count_changes: {
        Row: {
          created_at: string
          experiment_id: number
          id: number
        }
        Insert: {
          created_at?: string
          experiment_id: number
          id?: number
        }
        Update: {
          created_at?: string
          experiment_id?: number
          id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_count_changes_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      cyl_experiment_trait_counts: {
        Row: {
          experiment_id: number
          n_traits: number
          updated_at: string
        }
        Insert: {
          experiment_id: number
          n_traits: number
          updated_at?: string
        }
        Update: {
          experiment_id?: number
          n_traits?: number
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_experiment_trait_counts_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: true
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      cyl_experiments: {
        Row: {
          created_at: string
          created_by: string | null
          deleted: boolean | null
          deleted_at: string | null
          description: string | null
          id: number
          name: string
          scientist_id: number | null
          slack_channel_url: string | null
          species_id: number | null
        }
        Insert: {
          created_at?: string
          created_by?: string | null
          deleted?: boolean | null
          deleted_at?: string | null
          description?: string | null
          id?: number
          name: string
          scientist_id?: number | null
          slack_channel_url?: string | null
          species_id?: number | null
        }
        Update: {
          created_at?: string
          created_by?: string | null
          deleted?: boolean | null
          deleted_at?: string | null
          description?: string | null
          id?: number
          name?: string
          scientist_id?: number | null
          slack_channel_url?: string | null
          species_id?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_experiments_scientist_id_fkey"
            columns: ["scientist_id"]
            isOneToOne: false
            referencedRelation: "people"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "cyl_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_image_traits: {
        Row: {
          id: number
          image_id: number
          name: string
          value: number | null
        }
        Insert: {
          id?: number
          image_id: number
          name: string
          value?: number | null
        }
        Update: {
          id?: number
          image_id?: number
          name?: string
          value?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_image_traits_image_id_fkey"
            columns: ["image_id"]
            isOneToOne: false
            referencedRelation: "cyl_images"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_images: {
        Row: {
          date_scanned: string | null
          frame_number: number | null
          id: number
          object_path: string | null
          scan_id: number | null
          status: string | null
          uploaded_at: string | null
        }
        Insert: {
          date_scanned?: string | null
          frame_number?: number | null
          id?: number
          object_path?: string | null
          scan_id?: number | null
          status?: string | null
          uploaded_at?: string | null
        }
        Update: {
          date_scanned?: string | null
          frame_number?: number | null
          id?: number
          object_path?: string | null
          scan_id?: number | null
          status?: string | null
          uploaded_at?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_images_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_images_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      cyl_pipeline_run_scans: {
        Row: {
          argo_workflow_name: string | null
          attempts: number
          batch_index: number | null
          created_at: string
          error_message: string | null
          id: number
          run_id: number
          scan_id: number
          source_id: number | null
          status: string
          updated_at: string
        }
        Insert: {
          argo_workflow_name?: string | null
          attempts?: number
          batch_index?: number | null
          created_at?: string
          error_message?: string | null
          id?: number
          run_id: number
          scan_id: number
          source_id?: number | null
          status?: string
          updated_at?: string
        }
        Update: {
          argo_workflow_name?: string | null
          attempts?: number
          batch_index?: number | null
          created_at?: string
          error_message?: string | null
          id?: number
          run_id?: number
          scan_id?: number
          source_id?: number | null
          status?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "cyl_pipeline_run_scans_run_id_fkey"
            columns: ["run_id"]
            isOneToOne: false
            referencedRelation: "cyl_pipeline_runs"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_pipeline_run_scans_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_pipeline_run_scans_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
          {
            foreignKeyName: "cyl_pipeline_run_scans_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_pipeline_run_workflows: {
        Row: {
          argo_workflow_name: string
          observed_at: string
          phase: string
          run_id: number
        }
        Insert: {
          argo_workflow_name: string
          observed_at?: string
          phase: string
          run_id: number
        }
        Update: {
          argo_workflow_name?: string
          observed_at?: string
          phase?: string
          run_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_pipeline_run_workflows_run_id_fkey"
            columns: ["run_id"]
            isOneToOne: false
            referencedRelation: "cyl_pipeline_runs"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_pipeline_runs: {
        Row: {
          completed_at: string | null
          created_at: string
          done_count: number
          error_message: string | null
          failed_count: number
          id: number
          params: Json
          poller_concluded_at: string | null
          requested_by: string | null
          reused_count: number
          scan_count: number
          status: string
          submitted_at: string | null
          target_id: number | null
          target_level: string
        }
        Insert: {
          completed_at?: string | null
          created_at?: string
          done_count?: number
          error_message?: string | null
          failed_count?: number
          id?: number
          params?: Json
          poller_concluded_at?: string | null
          requested_by?: string | null
          reused_count?: number
          scan_count?: number
          status?: string
          submitted_at?: string | null
          target_id?: number | null
          target_level: string
        }
        Update: {
          completed_at?: string | null
          created_at?: string
          done_count?: number
          error_message?: string | null
          failed_count?: number
          id?: number
          params?: Json
          poller_concluded_at?: string | null
          requested_by?: string | null
          reused_count?: number
          scan_count?: number
          status?: string
          submitted_at?: string | null
          target_id?: number | null
          target_level?: string
        }
        Relationships: []
      }
      cyl_plant_metadata: {
        Row: {
          id: string
          packet: string | null
          planting_date: string | null
          plating_date: string | null
          position: string | null
        }
        Insert: {
          id?: string
          packet?: string | null
          planting_date?: string | null
          plating_date?: string | null
          position?: string | null
        }
        Update: {
          id?: string
          packet?: string | null
          planting_date?: string | null
          plating_date?: string | null
          position?: string | null
        }
        Relationships: []
      }
      cyl_plants: {
        Row: {
          accession_id: number | null
          created_at: string
          germ_day: number | null
          germ_day_color: string | null
          id: number
          qr_code: string | null
          wave_id: number | null
        }
        Insert: {
          accession_id?: number | null
          created_at?: string
          germ_day?: number | null
          germ_day_color?: string | null
          id?: number
          qr_code?: string | null
          wave_id?: number | null
        }
        Update: {
          accession_id?: number | null
          created_at?: string
          germ_day?: number | null
          germ_day_color?: string | null
          id?: number
          qr_code?: string | null
          wave_id?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["wave_id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["wave_id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["wave_id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["wave_id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "cyl_waves"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_plants_wave_id_fkey"
            columns: ["wave_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["wave_id"]
          },
        ]
      }
      cyl_plants_metadata: {
        Row: {
          avg_root_mass: number | null
          avg_root_shoot_ratio: number | null
          avg_shoot_mass: number | null
          group_id: string | null
          id: string
          packet: string | null
          plant_count: number | null
          planting_date: string | null
          plating_date: string | null
          position: string | null
          root_mass: number | null
          shoot_mass: number | null
          tubemass_no_cap_empty_root: number | null
          tubemass_plus_root: number | null
          tubemass_plus_shoot: number | null
        }
        Insert: {
          avg_root_mass?: number | null
          avg_root_shoot_ratio?: number | null
          avg_shoot_mass?: number | null
          group_id?: string | null
          id?: string
          packet?: string | null
          plant_count?: number | null
          planting_date?: string | null
          plating_date?: string | null
          position?: string | null
          root_mass?: number | null
          shoot_mass?: number | null
          tubemass_no_cap_empty_root?: number | null
          tubemass_plus_root?: number | null
          tubemass_plus_shoot?: number | null
        }
        Update: {
          avg_root_mass?: number | null
          avg_root_shoot_ratio?: number | null
          avg_shoot_mass?: number | null
          group_id?: string | null
          id?: string
          packet?: string | null
          plant_count?: number | null
          planting_date?: string | null
          plating_date?: string | null
          position?: string | null
          root_mass?: number | null
          shoot_mass?: number | null
          tubemass_no_cap_empty_root?: number | null
          tubemass_plus_root?: number | null
          tubemass_plus_shoot?: number | null
        }
        Relationships: []
      }
      cyl_qc_codes: {
        Row: {
          created_at: string
          id: number
          plant_id: number
          value: string
        }
        Insert: {
          created_at?: string
          id?: number
          plant_id: number
          value: string
        }
        Update: {
          created_at?: string
          id?: number
          plant_id?: number
          value?: string
        }
        Relationships: [
          {
            foreignKeyName: "cyl_qc_codes_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "cyl_qc_codes_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_qc_codes_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "cyl_qc_codes_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["plant_id"]
          },
        ]
      }
      cyl_qc_set_codes: {
        Row: {
          code_id: number
          id: number
          set_id: number
        }
        Insert: {
          code_id: number
          id?: number
          set_id: number
        }
        Update: {
          code_id?: number
          id?: number
          set_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_qc_set_codes_code_id_fkey"
            columns: ["code_id"]
            isOneToOne: false
            referencedRelation: "cyl_qc_codes"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_qc_set_codes_set_id_fkey"
            columns: ["set_id"]
            isOneToOne: false
            referencedRelation: "cyl_qc_sets"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_qc_sets: {
        Row: {
          created_at: string
          experiment_id: number | null
          id: number
          name: string
          notes: string | null
        }
        Insert: {
          created_at?: string
          experiment_id?: number | null
          id?: number
          name: string
          notes?: string | null
        }
        Update: {
          created_at?: string
          experiment_id?: number | null
          id?: number
          name?: string
          notes?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_qc_sets_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      cyl_scan_intermediates: {
        Row: {
          box_link: string | null
          checksum: string | null
          file_size: number | null
          id: number
          kind: string
          root_type: string
          s3_location: string | null
          scan_id: number
          source_id: number
        }
        Insert: {
          box_link?: string | null
          checksum?: string | null
          file_size?: number | null
          id?: number
          kind: string
          root_type: string
          s3_location?: string | null
          scan_id: number
          source_id: number
        }
        Update: {
          box_link?: string | null
          checksum?: string | null
          file_size?: number | null
          id?: number
          kind?: string
          root_type?: string
          s3_location?: string | null
          scan_id?: number
          source_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_intermediates_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_intermediates_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
          {
            foreignKeyName: "cyl_scan_intermediates_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scan_latest_source: {
        Row: {
          max_source_id: number | null
          scan_id: number
        }
        Insert: {
          max_source_id?: number | null
          scan_id: number
        }
        Update: {
          max_source_id?: number | null
          scan_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_latest_source_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_latest_source_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      cyl_scan_traits: {
        Row: {
          id: number
          scan_id: number
          source_id: number | null
          trait_id: number | null
          value: number | null
        }
        Insert: {
          id?: number
          scan_id: number
          source_id?: number | null
          trait_id?: number | null
          value?: number | null
        }
        Update: {
          id?: number
          scan_id?: number
          source_id?: number | null
          trait_id?: number | null
          value?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_trait_id_fkey"
            columns: ["trait_id"]
            isOneToOne: false
            referencedRelation: "cyl_traits"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scan_videos: {
        Row: {
          created_at: string | null
          frames: number | null
          id: string
          path: string
          scan_id: number
        }
        Insert: {
          created_at?: string | null
          frames?: number | null
          id?: string
          path: string
          scan_id: number
        }
        Update: {
          created_at?: string | null
          frames?: number | null
          id?: string
          path?: string
          scan_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_videos_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_videos_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      cyl_scanners: {
        Row: {
          id: number
          name: string | null
        }
        Insert: {
          id?: number
          name?: string | null
        }
        Update: {
          id?: number
          name?: string | null
        }
        Relationships: []
      }
      cyl_scans: {
        Row: {
          cyl_camera_settings_id: string | null
          date_scanned: string | null
          id: number
          phenotyper_id: number | null
          plant_age_days: number | null
          plant_id: number | null
          scanner_id: number | null
          scientist_id: number | null
          uploaded_at: string | null
        }
        Insert: {
          cyl_camera_settings_id?: string | null
          date_scanned?: string | null
          id?: number
          phenotyper_id?: number | null
          plant_age_days?: number | null
          plant_id?: number | null
          scanner_id?: number | null
          scientist_id?: number | null
          uploaded_at?: string | null
        }
        Update: {
          cyl_camera_settings_id?: string | null
          date_scanned?: string | null
          id?: number
          phenotyper_id?: number | null
          plant_age_days?: number | null
          plant_id?: number | null
          scanner_id?: number | null
          scientist_id?: number | null
          uploaded_at?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scans_cyl_camera_settings_id_fkey"
            columns: ["cyl_camera_settings_id"]
            isOneToOne: false
            referencedRelation: "cyl_camera_settings"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_phenotyper_id_fkey"
            columns: ["phenotyper_id"]
            isOneToOne: false
            referencedRelation: "phenotypers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "cyl_scans_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "cyl_scans_plant_id_fkey"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "cyl_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "cyl_scanners"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["scanner_id"]
          },
          {
            foreignKeyName: "fk_cyl_scans_scientist"
            columns: ["scientist_id"]
            isOneToOne: false
            referencedRelation: "cyl_scientists"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scientists: {
        Row: {
          email: string | null
          id: number
          scientist_name: string | null
        }
        Insert: {
          email?: string | null
          id?: number
          scientist_name?: string | null
        }
        Update: {
          email?: string | null
          id?: number
          scientist_name?: string | null
        }
        Relationships: []
      }
      cyl_trait_sources: {
        Row: {
          argo_workflow_name: string | null
          cyl_pipeline_run_id: number | null
          id: number
          idempotency_key: string | null
          metadata: Json | null
          name: string
          recipe_key: string | null
          recipe_key_version: number | null
          scan_id: number | null
        }
        Insert: {
          argo_workflow_name?: string | null
          cyl_pipeline_run_id?: number | null
          id?: number
          idempotency_key?: string | null
          metadata?: Json | null
          name: string
          recipe_key?: string | null
          recipe_key_version?: number | null
          scan_id?: number | null
        }
        Update: {
          argo_workflow_name?: string | null
          cyl_pipeline_run_id?: number | null
          id?: number
          idempotency_key?: string | null
          metadata?: Json | null
          name?: string
          recipe_key?: string | null
          recipe_key_version?: number | null
          scan_id?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_trait_sources_cyl_pipeline_run_id_fkey"
            columns: ["cyl_pipeline_run_id"]
            isOneToOne: false
            referencedRelation: "cyl_pipeline_runs"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_trait_sources_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_trait_sources_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      cyl_traits: {
        Row: {
          id: number
          name: string
        }
        Insert: {
          id?: number
          name: string
        }
        Update: {
          id?: number
          name?: string
        }
        Relationships: []
      }
      cyl_video_jobs: {
        Row: {
          completed_at: string | null
          created_at: string
          error_code: string | null
          error_message: string | null
          experiment_id: number
          frames_done: number | null
          frames_total: number | null
          id: string
          msg_id: number | null
          reads: number
          requested_by: string | null
          scan_id: number
          stage: string | null
          started_at: string | null
          status: string
          updated_at: string
        }
        Insert: {
          completed_at?: string | null
          created_at?: string
          error_code?: string | null
          error_message?: string | null
          experiment_id: number
          frames_done?: number | null
          frames_total?: number | null
          id?: string
          msg_id?: number | null
          reads?: number
          requested_by?: string | null
          scan_id: number
          stage?: string | null
          started_at?: string | null
          status?: string
          updated_at?: string
        }
        Update: {
          completed_at?: string | null
          created_at?: string
          error_code?: string | null
          error_message?: string | null
          experiment_id?: number
          frames_done?: number | null
          frames_total?: number | null
          id?: string
          msg_id?: number | null
          reads?: number
          requested_by?: string | null
          scan_id?: number
          stage?: string | null
          started_at?: string | null
          status?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_video_jobs_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      cyl_waves: {
        Row: {
          experiment_id: number | null
          id: number
          name: string | null
          number: number | null
        }
        Insert: {
          experiment_id?: number | null
          id?: number
          name?: string | null
          number?: number | null
        }
        Update: {
          experiment_id?: number | null
          id?: number
          name?: string | null
          number?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      experiment_progress_logs: {
        Row: {
          gene: string
          id: number
          images: Json | null
          links: Json | null
          message: string
          tags: Json | null
          timestamp: string
          user_email: string | null
        }
        Insert: {
          gene: string
          id?: number
          images?: Json | null
          links?: Json | null
          message: string
          tags?: Json | null
          timestamp?: string
          user_email?: string | null
        }
        Update: {
          gene?: string
          id?: number
          images?: Json | null
          links?: Json | null
          message?: string
          tags?: Json | null
          timestamp?: string
          user_email?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "fk_gene"
            columns: ["gene"]
            isOneToOne: false
            referencedRelation: "gene_candidates"
            referencedColumns: ["gene"]
          },
        ]
      }
      gene_candidate_scientists: {
        Row: {
          gene_candidate_id: string
          id: number
          scientist_id: number
        }
        Insert: {
          gene_candidate_id: string
          id?: number
          scientist_id: number
        }
        Update: {
          gene_candidate_id?: string
          id?: number
          scientist_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "gene_candidate_scientists_gene_candidate_id_fkey"
            columns: ["gene_candidate_id"]
            isOneToOne: false
            referencedRelation: "gene_candidates"
            referencedColumns: ["gene"]
          },
          {
            foreignKeyName: "gene_candidate_scientists_scientist_id_fkey"
            columns: ["scientist_id"]
            isOneToOne: false
            referencedRelation: "people"
            referencedColumns: ["id"]
          },
        ]
      }
      gene_candidate_support: {
        Row: {
          candidate_id: string | null
          description: string | null
          primary_key: number
          source: string | null
        }
        Insert: {
          candidate_id?: string | null
          description?: string | null
          primary_key?: number
          source?: string | null
        }
        Update: {
          candidate_id?: string | null
          description?: string | null
          primary_key?: number
          source?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "gene_candidate_support_gene_fkey"
            columns: ["candidate_id"]
            isOneToOne: false
            referencedRelation: "gene_candidates"
            referencedColumns: ["gene"]
          },
        ]
      }
      gene_candidates: {
        Row: {
          category: string | null
          created_at: string
          created_by: string | null
          deleted_at: string | null
          disclosed_to_otd: boolean | null
          evidence_description: string | null
          experiment_plans_and_progress: string | null
          gene: string
          legacy_progress_logs_jsonb: Json | null
          publication_status: boolean | null
          status: string
          status_logs: Json | null
          translation_approval_date: string | null
        }
        Insert: {
          category?: string | null
          created_at?: string
          created_by?: string | null
          deleted_at?: string | null
          disclosed_to_otd?: boolean | null
          evidence_description?: string | null
          experiment_plans_and_progress?: string | null
          gene: string
          legacy_progress_logs_jsonb?: Json | null
          publication_status?: boolean | null
          status?: string
          status_logs?: Json | null
          translation_approval_date?: string | null
        }
        Update: {
          category?: string | null
          created_at?: string
          created_by?: string | null
          deleted_at?: string | null
          disclosed_to_otd?: boolean | null
          evidence_description?: string | null
          experiment_plans_and_progress?: string | null
          gene?: string
          legacy_progress_logs_jsonb?: Json | null
          publication_status?: boolean | null
          status?: string
          status_logs?: Json | null
          translation_approval_date?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "gene_candidates_gene_fkey"
            columns: ["gene"]
            isOneToOne: true
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      gene_orthologs: {
        Row: {
          gene_x: string
          gene_y: string
        }
        Insert: {
          gene_x: string
          gene_y: string
        }
        Update: {
          gene_x?: string
          gene_y?: string
        }
        Relationships: [
          {
            foreignKeyName: "gene_orthologs_gene_x_fkey"
            columns: ["gene_x"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
          {
            foreignKeyName: "gene_orthologs_gene_y_fkey"
            columns: ["gene_y"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      gene_patents: {
        Row: {
          description: string | null
          gene: string | null
          govt_id: string | null
          primary_key: number
          region: string | null
          response_date: string | null
          status: string | null
          submission_date: string | null
          type: string | null
        }
        Insert: {
          description?: string | null
          gene?: string | null
          govt_id?: string | null
          primary_key?: number
          region?: string | null
          response_date?: string | null
          status?: string | null
          submission_date?: string | null
          type?: string | null
        }
        Update: {
          description?: string | null
          gene?: string | null
          govt_id?: string | null
          primary_key?: number
          region?: string | null
          response_date?: string | null
          status?: string | null
          submission_date?: string | null
          type?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "gene_patents_gene_fkey"
            columns: ["gene"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      gene_progress_notes: {
        Row: {
          date: string | null
          description: string | null
          gene: string | null
          primary_key: number
        }
        Insert: {
          date?: string | null
          description?: string | null
          gene?: string | null
          primary_key?: number
        }
        Update: {
          date?: string | null
          description?: string | null
          gene?: string | null
          primary_key?: number
        }
        Relationships: [
          {
            foreignKeyName: "gene_progress_notes_gene_fkey"
            columns: ["gene"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      genes: {
        Row: {
          gene_id: string
          long_description: string | null
          ortho_group: string | null
          ortho_group_row_number: number | null
          reference_id: number | null
          short_description: string | null
          short_id: string | null
          standard_name: string | null
          symbol: string | null
        }
        Insert: {
          gene_id: string
          long_description?: string | null
          ortho_group?: string | null
          ortho_group_row_number?: number | null
          reference_id?: number | null
          short_description?: string | null
          short_id?: string | null
          standard_name?: string | null
          symbol?: string | null
        }
        Update: {
          gene_id?: string
          long_description?: string | null
          ortho_group?: string | null
          ortho_group_row_number?: number | null
          reference_id?: number | null
          short_description?: string | null
          short_id?: string | null
          standard_name?: string | null
          symbol?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "genes_reference_id_fkey"
            columns: ["reference_id"]
            isOneToOne: false
            referencedRelation: "assemblies"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_annotation_builds: {
        Row: {
          build: number
          created_at: string
          created_by: string
          file_bytes: number | null
          file_path: string
          file_sha256: string | null
          gene_count: number | null
          id: number
          ready_at: string | null
          source: string
          status: string
          term_count: number | null
          tool_versions: Json
          version_id: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        Insert: {
          build: number
          created_at?: string
          created_by: string
          file_bytes?: number | null
          file_path: string
          file_sha256?: string | null
          gene_count?: number | null
          id?: number
          ready_at?: string | null
          source: string
          status?: string
          term_count?: number | null
          tool_versions?: Json
          version_id: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Update: {
          build?: number
          created_at?: string
          created_by?: string
          file_bytes?: number | null
          file_path?: string
          file_sha256?: string | null
          gene_count?: number | null
          id?: number
          ready_at?: string | null
          source?: string
          status?: string
          term_count?: number | null
          tool_versions?: Json
          version_id?: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "genome_annotation_builds_version_id_fkey"
            columns: ["version_id"]
            isOneToOne: false
            referencedRelation: "genome_reference_versions"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_browser_builds: {
        Row: {
          build: number
          created_at: string
          created_by: string
          files: Json | null
          folder: string
          gene_count: number | null
          id: number
          ready_at: string | null
          status: string
          tool_versions: Json
          version_id: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        Insert: {
          build: number
          created_at?: string
          created_by: string
          files?: Json | null
          folder: string
          gene_count?: number | null
          id?: number
          ready_at?: string | null
          status?: string
          tool_versions?: Json
          version_id: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Update: {
          build?: number
          created_at?: string
          created_by?: string
          files?: Json | null
          folder?: string
          gene_count?: number | null
          id?: number
          ready_at?: string | null
          status?: string
          tool_versions?: Json
          version_id?: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "genome_browser_builds_version_id_fkey"
            columns: ["version_id"]
            isOneToOne: false
            referencedRelation: "genome_reference_versions"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_browser_genes: {
        Row: {
          browser_build_id: number
          contig: string
          gene_end: number
          gene_id: string
          gene_name: string | null
          gene_start: number
          strand: string
        }
        Insert: {
          browser_build_id: number
          contig: string
          gene_end: number
          gene_id: string
          gene_name?: string | null
          gene_start: number
          strand: string
        }
        Update: {
          browser_build_id?: number
          contig?: string
          gene_end?: number
          gene_id?: string
          gene_name?: string | null
          gene_start?: number
          strand?: string
        }
        Relationships: [
          {
            foreignKeyName: "genome_browser_genes_browser_build_id_fkey"
            columns: ["browser_build_id"]
            isOneToOne: false
            referencedRelation: "genome_browser_builds"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_reference_versions: {
        Row: {
          annotation: string | null
          assembly: string | null
          created_at: string
          created_by: string
          fasta_bytes: number | null
          fasta_path: string
          fasta_sha256: string | null
          genome_id: number
          gtf_bytes: number | null
          gtf_path: string
          gtf_sha256: string | null
          id: number
          notes: string | null
          ready_at: string | null
          source_url: string | null
          status: string
          version: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        Insert: {
          annotation?: string | null
          assembly?: string | null
          created_at?: string
          created_by: string
          fasta_bytes?: number | null
          fasta_path: string
          fasta_sha256?: string | null
          genome_id: number
          gtf_bytes?: number | null
          gtf_path: string
          gtf_sha256?: string | null
          id?: number
          notes?: string | null
          ready_at?: string | null
          source_url?: string | null
          status?: string
          version: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Update: {
          annotation?: string | null
          assembly?: string | null
          created_at?: string
          created_by?: string
          fasta_bytes?: number | null
          fasta_path?: string
          fasta_sha256?: string | null
          genome_id?: number
          gtf_bytes?: number | null
          gtf_path?: string
          gtf_sha256?: string | null
          id?: number
          notes?: string | null
          ready_at?: string | null
          source_url?: string | null
          status?: string
          version?: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "genome_reference_versions_genome_id_fkey"
            columns: ["genome_id"]
            isOneToOne: false
            referencedRelation: "genome_references"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_references: {
        Row: {
          created_at: string
          created_by: string
          description: string | null
          id: number
          name: string
          next_version: number
          species_id: number
        }
        Insert: {
          created_at?: string
          created_by: string
          description?: string | null
          id?: number
          name: string
          next_version?: number
          species_id: number
        }
        Update: {
          created_at?: string
          created_by?: string
          description?: string | null
          id?: number
          name?: string
          next_version?: number
          species_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "genome_references_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_variant_samples: {
        Row: {
          accession_id: number | null
          sample_name: string
          variant_set_id: number
        }
        Insert: {
          accession_id?: number | null
          sample_name: string
          variant_set_id: number
        }
        Update: {
          accession_id?: number | null
          sample_name?: string
          variant_set_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "genome_variant_samples_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "genome_variant_samples_variant_set_id_fkey"
            columns: ["variant_set_id"]
            isOneToOne: false
            referencedRelation: "genome_variant_sets"
            referencedColumns: ["id"]
          },
        ]
      }
      genome_variant_sets: {
        Row: {
          citation: string | null
          cli_version: string
          created_at: string
          created_by: string
          description: string | null
          doi: string | null
          files: Json | null
          filters: Json
          folder: string
          id: number
          name: string
          ready_at: string | null
          sample_count: number | null
          set_number: number
          source_url: string | null
          status: string
          variant_count: number | null
          version_id: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        Insert: {
          citation?: string | null
          cli_version: string
          created_at?: string
          created_by: string
          description?: string | null
          doi?: string | null
          files?: Json | null
          filters: Json
          folder: string
          id?: number
          name: string
          ready_at?: string | null
          sample_count?: number | null
          set_number: number
          source_url?: string | null
          status?: string
          variant_count?: number | null
          version_id: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Update: {
          citation?: string | null
          cli_version?: string
          created_at?: string
          created_by?: string
          description?: string | null
          doi?: string | null
          files?: Json | null
          filters?: Json
          folder?: string
          id?: number
          name?: string
          ready_at?: string | null
          sample_count?: number | null
          set_number?: number
          source_url?: string | null
          status?: string
          variant_count?: number | null
          version_id?: number
          withdrawn_at?: string | null
          withdrawn_reason?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "genome_variant_sets_version_id_fkey"
            columns: ["version_id"]
            isOneToOne: false
            referencedRelation: "genome_reference_versions"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_experiments: {
        Row: {
          accession_id: number | null
          created_at: string
          id: number
          name: string
          scientist_id: number | null
          species_id: number | null
          system_name: string | null
        }
        Insert: {
          accession_id?: number | null
          created_at?: string
          id?: number
          name: string
          scientist_id?: number | null
          species_id?: number | null
          system_name?: string | null
        }
        Update: {
          accession_id?: number | null
          created_at?: string
          id?: number
          name?: string
          scientist_id?: number | null
          species_id?: number | null
          system_name?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_experiments_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_experiments_scientist_id_fkey"
            columns: ["scientist_id"]
            isOneToOne: false
            referencedRelation: "cyl_scientists"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_images: {
        Row: {
          file_hash: string | null
          file_size_bytes: number | null
          id: number
          object_path: string
          scan_id: number
          uploaded_at: string
        }
        Insert: {
          file_hash?: string | null
          file_size_bytes?: number | null
          id?: number
          object_path: string
          scan_id: number
          uploaded_at?: string
        }
        Update: {
          file_hash?: string | null
          file_size_bytes?: number | null
          id?: number
          object_path?: string
          scan_id?: number
          uploaded_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "gravi_images_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "gravi_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_images_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: true
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["scan_id"]
          },
        ]
      }
      gravi_plate_video_jobs: {
        Row: {
          completed_at: string | null
          created_at: string
          error_code: string | null
          error_message: string | null
          experiment_id: number
          frames_done: number | null
          frames_total: number | null
          id: string
          msg_id: number | null
          plate_id: string
          reads: number
          requested_by: string | null
          stage: string | null
          started_at: string | null
          status: string
          updated_at: string
          wave_number: number | null
        }
        Insert: {
          completed_at?: string | null
          created_at?: string
          error_code?: string | null
          error_message?: string | null
          experiment_id: number
          frames_done?: number | null
          frames_total?: number | null
          id?: string
          msg_id?: number | null
          plate_id: string
          reads?: number
          requested_by?: string | null
          stage?: string | null
          started_at?: string | null
          status?: string
          updated_at?: string
          wave_number?: number | null
        }
        Update: {
          completed_at?: string | null
          created_at?: string
          error_code?: string | null
          error_message?: string | null
          experiment_id?: number
          frames_done?: number | null
          frames_total?: number | null
          id?: string
          msg_id?: number | null
          plate_id?: string
          reads?: number
          requested_by?: string | null
          stage?: string | null
          started_at?: string | null
          status?: string
          updated_at?: string
          wave_number?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_plate_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_plate_video_jobs_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      gravi_plate_videos: {
        Row: {
          duration_seconds: number | null
          experiment_id: number
          file_hash: string | null
          file_size_bytes: number | null
          fps: number | null
          frame_count: number | null
          generated_at: string
          id: number
          object_path: string
          plate_id: string
          session_id: number | null
          wave_number: number | null
        }
        Insert: {
          duration_seconds?: number | null
          experiment_id: number
          file_hash?: string | null
          file_size_bytes?: number | null
          fps?: number | null
          frame_count?: number | null
          generated_at?: string
          id?: number
          object_path: string
          plate_id: string
          session_id?: number | null
          wave_number?: number | null
        }
        Update: {
          duration_seconds?: number | null
          experiment_id?: number
          file_hash?: string | null
          file_size_bytes?: number | null
          fps?: number | null
          frame_count?: number | null
          generated_at?: string
          id?: number
          object_path?: string
          plate_id?: string
          session_id?: number | null
          wave_number?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_plate_videos_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_plate_videos_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "gravi_plate_videos_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_scan_metadata_accession: {
        Row: {
          accession_id: number | null
          accession_name: string
          created_at: string
          custom_note: string | null
          id: number
          plate_id: string
          transplant_date: string | null
          wave_number: number | null
        }
        Insert: {
          accession_id?: number | null
          accession_name: string
          created_at?: string
          custom_note?: string | null
          id?: number
          plate_id: string
          transplant_date?: string | null
          wave_number?: number | null
        }
        Update: {
          accession_id?: number | null
          accession_name?: string
          created_at?: string
          custom_note?: string | null
          id?: number
          plate_id?: string
          transplant_date?: string | null
          wave_number?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scan_metadata_accession_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_scan_metadata_section_plants: {
        Row: {
          created_at: string
          id: number
          plant_qr: string
          section_id: number
        }
        Insert: {
          created_at?: string
          id?: number
          plant_qr: string
          section_id: number
        }
        Update: {
          created_at?: string
          id?: number
          plant_qr?: string
          section_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scan_metadata_section_plants_section_id_fkey"
            columns: ["section_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_metadata_sections"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_scan_metadata_sections: {
        Row: {
          created_at: string
          id: number
          medium: string | null
          metadata_id: number
          plate_section_id: string
        }
        Insert: {
          created_at?: string
          id?: number
          medium?: string | null
          metadata_id: number
          plate_section_id: string
        }
        Update: {
          created_at?: string
          id?: number
          medium?: string | null
          metadata_id?: number
          plate_section_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scan_metadata_sections_metadata_id_fkey"
            columns: ["metadata_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_metadata_accession"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_scan_sessions: {
        Row: {
          actual_duration_seconds: number | null
          cancelled: boolean
          completed_at: string | null
          duration_seconds: number | null
          experiment_id: number
          id: number
          interval_seconds: number | null
          phenotyper_id: number | null
          scan_mode: string
          started_at: string
          total_cycles: number | null
        }
        Insert: {
          actual_duration_seconds?: number | null
          cancelled?: boolean
          completed_at?: string | null
          duration_seconds?: number | null
          experiment_id: number
          id?: number
          interval_seconds?: number | null
          phenotyper_id?: number | null
          scan_mode?: string
          started_at?: string
          total_cycles?: number | null
        }
        Update: {
          actual_duration_seconds?: number | null
          cancelled?: boolean
          completed_at?: string | null
          duration_seconds?: number | null
          experiment_id?: number
          id?: number
          interval_seconds?: number | null
          phenotyper_id?: number | null
          scan_mode?: string
          started_at?: string
          total_cycles?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scan_sessions_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scan_sessions_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "gravi_scan_sessions_phenotyper_id_fkey"
            columns: ["phenotyper_id"]
            isOneToOne: false
            referencedRelation: "phenotypers"
            referencedColumns: ["id"]
          },
        ]
      }
      gravi_scanners: {
        Row: {
          created_at: string
          id: number
          name: string
          product_id: string | null
          vendor_id: string | null
        }
        Insert: {
          created_at?: string
          id?: number
          name: string
          product_id?: string | null
          vendor_id?: string | null
        }
        Update: {
          created_at?: string
          id?: number
          name?: string
          product_id?: string | null
          vendor_id?: string | null
        }
        Relationships: []
      }
      gravi_scans: {
        Row: {
          capture_date: string
          custom_note: string | null
          cycle_number: number | null
          experiment_id: number
          format: string
          grid_mode: string
          id: number
          metadata_id: number | null
          phenotyper_id: number | null
          plate_id: string | null
          plate_index: string
          resolution: number
          scanner_id: number | null
          session_id: number | null
          transplant_date: string | null
          uploaded_at: string | null
          wave_number: number | null
        }
        Insert: {
          capture_date?: string
          custom_note?: string | null
          cycle_number?: number | null
          experiment_id: number
          format?: string
          grid_mode: string
          id?: number
          metadata_id?: number | null
          phenotyper_id?: number | null
          plate_id?: string | null
          plate_index: string
          resolution: number
          scanner_id?: number | null
          session_id?: number | null
          transplant_date?: string | null
          uploaded_at?: string | null
          wave_number?: number | null
        }
        Update: {
          capture_date?: string
          custom_note?: string | null
          cycle_number?: number | null
          experiment_id?: number
          format?: string
          grid_mode?: string
          id?: number
          metadata_id?: number | null
          phenotyper_id?: number | null
          plate_id?: string | null
          plate_index?: string
          resolution?: number
          scanner_id?: number | null
          session_id?: number | null
          transplant_date?: string | null
          uploaded_at?: string | null
          wave_number?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scans_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "gravi_scans_metadata_id_fkey"
            columns: ["metadata_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_metadata_accession"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_phenotyper_id_fkey"
            columns: ["phenotyper_id"]
            isOneToOne: false
            referencedRelation: "phenotypers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "gravi_scanners"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["scanner_id"]
          },
          {
            foreignKeyName: "gravi_scans_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      ortho_gene_id_map: {
        Row: {
          gene_ids: Json | null
          id: number
          ortho_group: string
        }
        Insert: {
          gene_ids?: Json | null
          id?: number
          ortho_group: string
        }
        Update: {
          gene_ids?: Json | null
          id?: number
          ortho_group?: string
        }
        Relationships: []
      }
      orthogroup_runs: {
        Row: {
          computed_at: string
          id: number
          is_active: boolean
          notes: string | null
          run_name: string
          source: string | null
        }
        Insert: {
          computed_at?: string
          id?: number
          is_active?: boolean
          notes?: string | null
          run_name: string
          source?: string | null
        }
        Update: {
          computed_at?: string
          id?: number
          is_active?: boolean
          notes?: string | null
          run_name?: string
          source?: string | null
        }
        Relationships: []
      }
      orthogroups: {
        Row: {
          created_at: string
          orthogroup: string
          protein_uid: string
          run_id: number
        }
        Insert: {
          created_at?: string
          orthogroup: string
          protein_uid: string
          run_id: number
        }
        Update: {
          created_at?: string
          orthogroup?: string
          protein_uid?: string
          run_id?: number
        }
        Relationships: [
          {
            foreignKeyName: "orthogroups_protein_uid_fkey"
            columns: ["protein_uid"]
            isOneToOne: false
            referencedRelation: "proteins"
            referencedColumns: ["uid"]
          },
          {
            foreignKeyName: "orthogroups_run_id_fkey"
            columns: ["run_id"]
            isOneToOne: false
            referencedRelation: "orthogroup_runs"
            referencedColumns: ["id"]
          },
        ]
      }
      people: {
        Row: {
          email: string | null
          id: number
          name: string | null
        }
        Insert: {
          email?: string | null
          id?: number
          name?: string | null
        }
        Update: {
          email?: string | null
          id?: number
          name?: string | null
        }
        Relationships: []
      }
      phenotypers: {
        Row: {
          email: string | null
          first_name: string | null
          id: number
          last_name: string | null
          user_id: string | null
        }
        Insert: {
          email?: string | null
          first_name?: string | null
          id?: number
          last_name?: string | null
          user_id?: string | null
        }
        Update: {
          email?: string | null
          first_name?: string | null
          id?: number
          last_name?: string | null
          user_id?: string | null
        }
        Relationships: []
      }
      plate_plant_traits_list: {
        Row: {
          created_at: string
          id: number
          plant_trait: string | null
        }
        Insert: {
          created_at?: string
          id?: number
          plant_trait?: string | null
        }
        Update: {
          created_at?: string
          id?: number
          plant_trait?: string | null
        }
        Relationships: []
      }
      plates_exp: {
        Row: {
          blob_storage_path: string | null
          created_at: string
          experiment_name: string | null
          file_path: string | null
          genotype: string | null
          id: number
          plant_age: string | null
          planting_date: string | null
          plate_id: string | null
          pos_genotype_grid: Json | null
          scan_date: string | null
          scan_filename: string | null
          seedling_per_plate: number | null
          treatment: string | null
        }
        Insert: {
          blob_storage_path?: string | null
          created_at?: string
          experiment_name?: string | null
          file_path?: string | null
          genotype?: string | null
          id?: number
          plant_age?: string | null
          planting_date?: string | null
          plate_id?: string | null
          pos_genotype_grid?: Json | null
          scan_date?: string | null
          scan_filename?: string | null
          seedling_per_plate?: number | null
          treatment?: string | null
        }
        Update: {
          blob_storage_path?: string | null
          created_at?: string
          experiment_name?: string | null
          file_path?: string | null
          genotype?: string | null
          id?: number
          plant_age?: string | null
          planting_date?: string | null
          plate_id?: string | null
          pos_genotype_grid?: Json | null
          scan_date?: string | null
          scan_filename?: string | null
          seedling_per_plate?: number | null
          treatment?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "plates_exp_blob_storage_path_fkey"
            columns: ["blob_storage_path"]
            isOneToOne: false
            referencedRelation: "plates_source_table"
            referencedColumns: ["id"]
          },
        ]
      }
      plates_scan_trait: {
        Row: {
          id: number
          plant_id: string | null
          plate_id: number | null
          source_id: number | null
          trait_id: number | null
          value: number | null
        }
        Insert: {
          id?: number
          plant_id?: string | null
          plate_id?: number | null
          source_id?: number | null
          trait_id?: number | null
          value?: number | null
        }
        Update: {
          id?: number
          plant_id?: string | null
          plate_id?: number | null
          source_id?: number | null
          trait_id?: number | null
          value?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "plates_scan_trait_plate_id_fkey"
            columns: ["plate_id"]
            isOneToOne: false
            referencedRelation: "plates_exp"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "plates_scan_trait_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "plates_trait_source"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "plates_scan_trait_trait_id_fkey"
            columns: ["trait_id"]
            isOneToOne: false
            referencedRelation: "plate_plant_traits_list"
            referencedColumns: ["id"]
          },
        ]
      }
      plates_source_table: {
        Row: {
          created_at: string | null
          file_path: string | null
          id: string
        }
        Insert: {
          created_at?: string | null
          file_path?: string | null
          id?: string
        }
        Update: {
          created_at?: string | null
          file_path?: string | null
          id?: string
        }
        Relationships: []
      }
      plates_trait_source: {
        Row: {
          id: number
          source: string | null
        }
        Insert: {
          id?: number
          source?: string | null
        }
        Update: {
          id?: number
          source?: string | null
        }
        Relationships: []
      }
      protein_embedding_models: {
        Row: {
          created_at: string
          description: string | null
          dimension: number
          display_name: string
          is_active: boolean
          model_id: string
          table_suffix: string
        }
        Insert: {
          created_at?: string
          description?: string | null
          dimension: number
          display_name: string
          is_active?: boolean
          model_id: string
          table_suffix: string
        }
        Update: {
          created_at?: string
          description?: string | null
          dimension?: number
          display_name?: string
          is_active?: boolean
          model_id?: string
          table_suffix?: string
        }
        Relationships: []
      }
      protein_embedding_runs: {
        Row: {
          checkpoint_hash: string
          computed_at: string
          id: number
          layer: number | null
          model_id: string
          notes: string | null
          pooling: string
          sequence_source: string
          software_version: string | null
        }
        Insert: {
          checkpoint_hash: string
          computed_at?: string
          id?: number
          layer?: number | null
          model_id: string
          notes?: string | null
          pooling: string
          sequence_source: string
          software_version?: string | null
        }
        Update: {
          checkpoint_hash?: string
          computed_at?: string
          id?: number
          layer?: number | null
          model_id?: string
          notes?: string | null
          pooling?: string
          sequence_source?: string
          software_version?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "protein_embedding_runs_model_id_fkey"
            columns: ["model_id"]
            isOneToOne: false
            referencedRelation: "protein_embedding_models"
            referencedColumns: ["model_id"]
          },
        ]
      }
      protein_embeddings_esm2: {
        Row: {
          created_at: string
          embedding: string
          uid: string
        }
        Insert: {
          created_at?: string
          embedding: string
          uid: string
        }
        Update: {
          created_at?: string
          embedding?: string
          uid?: string
        }
        Relationships: [
          {
            foreignKeyName: "protein_embeddings_esm2_uid_fkey"
            columns: ["uid"]
            isOneToOne: true
            referencedRelation: "proteins"
            referencedColumns: ["uid"]
          },
        ]
      }
      protein_embeddings_esm3: {
        Row: {
          created_at: string
          embedding: string
          run_id: number
          uid: string
        }
        Insert: {
          created_at?: string
          embedding: string
          run_id: number
          uid: string
        }
        Update: {
          created_at?: string
          embedding?: string
          run_id?: number
          uid?: string
        }
        Relationships: [
          {
            foreignKeyName: "protein_embeddings_esm3_run_id_fkey"
            columns: ["run_id"]
            isOneToOne: false
            referencedRelation: "protein_embedding_runs"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "protein_embeddings_esm3_uid_fkey"
            columns: ["uid"]
            isOneToOne: true
            referencedRelation: "proteins"
            referencedColumns: ["uid"]
          },
        ]
      }
      proteins: {
        Row: {
          accession_id: number | null
          created_at: string
          gene_id: string | null
          raw_gene_id: string | null
          species: string | null
          species_id: number | null
          uid: string
        }
        Insert: {
          accession_id?: number | null
          created_at?: string
          gene_id?: string | null
          raw_gene_id?: string | null
          species?: string | null
          species_id?: number | null
          uid: string
        }
        Update: {
          accession_id?: number | null
          created_at?: string
          gene_id?: string | null
          raw_gene_id?: string | null
          species?: string | null
          species_id?: number | null
          uid?: string
        }
        Relationships: [
          {
            foreignKeyName: "proteins_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "arabidopsis_accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "proteins_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      rhizovision_accessions: {
        Row: {
          accession: string | null
          id: number
          type: string | null
        }
        Insert: {
          accession?: string | null
          id?: number
          type?: string | null
        }
        Update: {
          accession?: string | null
          id?: number
          type?: string | null
        }
        Relationships: []
      }
      rhizovision_experiments: {
        Row: {
          created_at: string | null
          experiment_name: string
          id: number
          scientist_email: string | null
          scientist_name: string | null
        }
        Insert: {
          created_at?: string | null
          experiment_name: string
          id?: number
          scientist_email?: string | null
          scientist_name?: string | null
        }
        Update: {
          created_at?: string | null
          experiment_name?: string
          id?: number
          scientist_email?: string | null
          scientist_name?: string | null
        }
        Relationships: []
      }
      rhizovision_images: {
        Row: {
          feature_image_path: string[] | null
          id: number
          plant_id: string
          segmentation_image_path: string[] | null
        }
        Insert: {
          feature_image_path?: string[] | null
          id?: number
          plant_id: string
          segmentation_image_path?: string[] | null
        }
        Update: {
          feature_image_path?: string[] | null
          id?: number
          plant_id?: string
          segmentation_image_path?: string[] | null
        }
        Relationships: []
      }
      rhizovision_results: {
        Row: {
          accession: number | null
          average_diameter: number | null
          convex_area: number | null
          experiment_id: number | null
          id: number
          lower_root_area: number | null
          maximum_diameter: number | null
          median_diameter: number | null
          network_area: number | null
          number_of_root_tips: number | null
          other_features: Json | null
          perimeter: number | null
          plant_id: string
          rhizovision_settings_id: number | null
          solidity: number | null
          surface_area: number | null
          total_root_length: number | null
          volume: number | null
        }
        Insert: {
          accession?: number | null
          average_diameter?: number | null
          convex_area?: number | null
          experiment_id?: number | null
          id?: number
          lower_root_area?: number | null
          maximum_diameter?: number | null
          median_diameter?: number | null
          network_area?: number | null
          number_of_root_tips?: number | null
          other_features?: Json | null
          perimeter?: number | null
          plant_id: string
          rhizovision_settings_id?: number | null
          solidity?: number | null
          surface_area?: number | null
          total_root_length?: number | null
          volume?: number | null
        }
        Update: {
          accession?: number | null
          average_diameter?: number | null
          convex_area?: number | null
          experiment_id?: number | null
          id?: number
          lower_root_area?: number | null
          maximum_diameter?: number | null
          median_diameter?: number | null
          network_area?: number | null
          number_of_root_tips?: number | null
          other_features?: Json | null
          perimeter?: number | null
          plant_id?: string
          rhizovision_settings_id?: number | null
          solidity?: number | null
          surface_area?: number | null
          total_root_length?: number | null
          volume?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "fk_rviz_images"
            columns: ["plant_id"]
            isOneToOne: false
            referencedRelation: "rhizovision_images"
            referencedColumns: ["plant_id"]
          },
          {
            foreignKeyName: "rhizovision_results_accession_fkey"
            columns: ["accession"]
            isOneToOne: false
            referencedRelation: "rhizovision_accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rhizovision_results_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "rhizovision_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rhizovision_results_rhizovision_settings_id_fkey"
            columns: ["rhizovision_settings_id"]
            isOneToOne: false
            referencedRelation: "rhizovision_settings"
            referencedColumns: ["id"]
          },
        ]
      }
      rhizovision_settings: {
        Row: {
          id: number
          image_threshold_level: number | null
          pixel_to_mm_conversion: number | null
          root_pruning_threshold: number | null
          root_type: string
        }
        Insert: {
          id?: number
          image_threshold_level?: number | null
          pixel_to_mm_conversion?: number | null
          root_pruning_threshold?: number | null
          root_type: string
        }
        Update: {
          id?: number
          image_threshold_level?: number | null
          pixel_to_mm_conversion?: number | null
          root_pruning_threshold?: number | null
          root_type?: string
        }
        Relationships: []
      }
      rnaseq_references: {
        Row: {
          created_at: string
          description: string | null
          id: number
          name: string
        }
        Insert: {
          created_at?: string
          description?: string | null
          id?: number
          name: string
        }
        Update: {
          created_at?: string
          description?: string | null
          id?: number
          name?: string
        }
        Relationships: []
      }
      rnaseq_runs: {
        Row: {
          argo_workflow_name: string | null
          completed_at: string | null
          created_at: string
          current_step: string | null
          dataset_id: number | null
          exit_code: number | null
          genome_version_id: number | null
          id: number
          message: string | null
          metadata: Json | null
          params: Json
          requested_by: string
          run_key: string
          status: string
          step_pods: Json | null
          submitted_at: string | null
          updated_at: string
          workflow_type: string
        }
        Insert: {
          argo_workflow_name?: string | null
          completed_at?: string | null
          created_at?: string
          current_step?: string | null
          dataset_id?: number | null
          exit_code?: number | null
          genome_version_id?: number | null
          id?: number
          message?: string | null
          metadata?: Json | null
          params: Json
          requested_by: string
          run_key: string
          status?: string
          step_pods?: Json | null
          submitted_at?: string | null
          updated_at?: string
          workflow_type: string
        }
        Update: {
          argo_workflow_name?: string | null
          completed_at?: string | null
          created_at?: string
          current_step?: string | null
          dataset_id?: number | null
          exit_code?: number | null
          genome_version_id?: number | null
          id?: number
          message?: string | null
          metadata?: Json | null
          params?: Json
          requested_by?: string
          run_key?: string
          status?: string
          step_pods?: Json | null
          submitted_at?: string | null
          updated_at?: string
          workflow_type?: string
        }
        Relationships: [
          {
            foreignKeyName: "rnaseq_runs_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: true
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "rnaseq_runs_genome_version_id_fkey"
            columns: ["genome_version_id"]
            isOneToOne: false
            referencedRelation: "genome_reference_versions"
            referencedColumns: ["id"]
          },
        ]
      }
      rnaseq_samples: {
        Row: {
          created_at: string
          fastq_count: number | null
          id: number
          name: string
          registered_by: string | null
          source: string
          source_ref: string | null
          total_bytes: number | null
        }
        Insert: {
          created_at?: string
          fastq_count?: number | null
          id?: number
          name: string
          registered_by?: string | null
          source?: string
          source_ref?: string | null
          total_bytes?: number | null
        }
        Update: {
          created_at?: string
          fastq_count?: number | null
          id?: number
          name?: string
          registered_by?: string | null
          source?: string
          source_ref?: string | null
          total_bytes?: number | null
        }
        Relationships: []
      }
      scrna_cells: {
        Row: {
          barcode: string | null
          cell_number: number
          cluster_id: string | null
          dataset_id: number
          facets: Json | null
          genotype_id: number | null
          id: number
          replicate: string | null
          x: number | null
          y: number | null
        }
        Insert: {
          barcode?: string | null
          cell_number: number
          cluster_id?: string | null
          dataset_id: number
          facets?: Json | null
          genotype_id?: number | null
          id?: number
          replicate?: string | null
          x?: number | null
          y?: number | null
        }
        Update: {
          barcode?: string | null
          cell_number?: number
          cluster_id?: string | null
          dataset_id?: number
          facets?: Json | null
          genotype_id?: number | null
          id?: number
          replicate?: string | null
          x?: number | null
          y?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_cells_cluster_fkey"
            columns: ["dataset_id", "cluster_id"]
            isOneToOne: false
            referencedRelation: "scrna_clusters"
            referencedColumns: ["dataset_id", "cluster_id"]
          },
          {
            foreignKeyName: "scrna_cells_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_cells_genotype_fkey"
            columns: ["dataset_id", "genotype_id"]
            isOneToOne: false
            referencedRelation: "scrna_genotypes"
            referencedColumns: ["dataset_id", "id"]
          },
        ]
      }
      scrna_cluster_neighbors: {
        Row: {
          cluster_id: string
          dataset_id: number
          neighbor_cluster_id: string
          rank: number
          similarity: number
        }
        Insert: {
          cluster_id: string
          dataset_id: number
          neighbor_cluster_id: string
          rank: number
          similarity: number
        }
        Update: {
          cluster_id?: string
          dataset_id?: number
          neighbor_cluster_id?: string
          rank?: number
          similarity?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_cluster_neighbors_dataset_id_cluster_id_fkey"
            columns: ["dataset_id", "cluster_id"]
            isOneToOne: false
            referencedRelation: "scrna_clusters"
            referencedColumns: ["dataset_id", "cluster_id"]
          },
          {
            foreignKeyName: "scrna_cluster_neighbors_dataset_id_neighbor_cluster_id_fkey"
            columns: ["dataset_id", "neighbor_cluster_id"]
            isOneToOne: false
            referencedRelation: "scrna_clusters"
            referencedColumns: ["dataset_id", "cluster_id"]
          },
        ]
      }
      scrna_cluster_stats: {
        Row: {
          cell_count: number
          centroid_x: number | null
          centroid_y: number | null
          cluster_id: string
          dataset_id: number
          markers: Json | null
          pct: number
        }
        Insert: {
          cell_count: number
          centroid_x?: number | null
          centroid_y?: number | null
          cluster_id: string
          dataset_id: number
          markers?: Json | null
          pct: number
        }
        Update: {
          cell_count?: number
          centroid_x?: number | null
          centroid_y?: number | null
          cluster_id?: string
          dataset_id?: number
          markers?: Json | null
          pct?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_cluster_stats_dataset_id_cluster_id_fkey"
            columns: ["dataset_id", "cluster_id"]
            isOneToOne: true
            referencedRelation: "scrna_clusters"
            referencedColumns: ["dataset_id", "cluster_id"]
          },
        ]
      }
      scrna_clusters: {
        Row: {
          cluster_id: string
          color: string | null
          dataset_id: number
          id: number
          name: string | null
          ordinal: number
          source: string | null
        }
        Insert: {
          cluster_id: string
          color?: string | null
          dataset_id: number
          id?: number
          name?: string | null
          ordinal: number
          source?: string | null
        }
        Update: {
          cluster_id?: string
          color?: string | null
          dataset_id?: number
          id?: number
          name?: string | null
          ordinal?: number
          source?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_clusters_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_counts: {
        Row: {
          counts_object_path: string | null
          dataset_id: number
          gene_id: number
          id: number
        }
        Insert: {
          counts_object_path?: string | null
          dataset_id: number
          gene_id: number
          id?: number
        }
        Update: {
          counts_object_path?: string | null
          dataset_id?: number
          gene_id?: number
          id?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_counts_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_counts_gene_id_fkey"
            columns: ["gene_id"]
            isOneToOne: false
            referencedRelation: "scrna_genes"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_datasets: {
        Row: {
          annotation: string | null
          assay: string | null
          assembly: string | null
          created_by: string | null
          deleted_at: string | null
          expression_units: string | null
          genome_version_id: number | null
          id: number
          ingested_at: string | null
          kind: string
          markers_method: string | null
          metadata: Json | null
          n_cells: number | null
          n_genes: number | null
          name: string
          pc_variance: number[] | null
          resolution: number | null
          scientist_id: number | null
          source_checksum: string | null
          species_id: number
          strain: string | null
          url: string | null
        }
        Insert: {
          annotation?: string | null
          assay?: string | null
          assembly?: string | null
          created_by?: string | null
          deleted_at?: string | null
          expression_units?: string | null
          genome_version_id?: number | null
          id?: number
          ingested_at?: string | null
          kind?: string
          markers_method?: string | null
          metadata?: Json | null
          n_cells?: number | null
          n_genes?: number | null
          name: string
          pc_variance?: number[] | null
          resolution?: number | null
          scientist_id?: number | null
          source_checksum?: string | null
          species_id: number
          strain?: string | null
          url?: string | null
        }
        Update: {
          annotation?: string | null
          assay?: string | null
          assembly?: string | null
          created_by?: string | null
          deleted_at?: string | null
          expression_units?: string | null
          genome_version_id?: number | null
          id?: number
          ingested_at?: string | null
          kind?: string
          markers_method?: string | null
          metadata?: Json | null
          n_cells?: number | null
          n_genes?: number | null
          name?: string
          pc_variance?: number[] | null
          resolution?: number | null
          scientist_id?: number | null
          source_checksum?: string | null
          species_id?: number
          strain?: string | null
          url?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_datasets_genome_version_id_fkey"
            columns: ["genome_version_id"]
            isOneToOne: false
            referencedRelation: "genome_reference_versions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_datasets_scientist_id_fkey"
            columns: ["scientist_id"]
            isOneToOne: false
            referencedRelation: "people"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "scrna_datasets_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_de: {
        Row: {
          cluster_id: string | null
          contrast: string | null
          dataset_id: number
          file_path: string | null
          group_kind: string | null
          group1: string | null
          group2: string | null
          id: number
          method: string | null
          n_genes_tested: number | null
          n_group1: number | null
          n_group2: number | null
          params_hash: string | null
          run_id: number | null
          tested: boolean | null
        }
        Insert: {
          cluster_id?: string | null
          contrast?: string | null
          dataset_id: number
          file_path?: string | null
          group_kind?: string | null
          group1?: string | null
          group2?: string | null
          id?: number
          method?: string | null
          n_genes_tested?: number | null
          n_group1?: number | null
          n_group2?: number | null
          params_hash?: string | null
          run_id?: number | null
          tested?: boolean | null
        }
        Update: {
          cluster_id?: string | null
          contrast?: string | null
          dataset_id?: number
          file_path?: string | null
          group_kind?: string | null
          group1?: string | null
          group2?: string | null
          id?: number
          method?: string | null
          n_genes_tested?: number | null
          n_group1?: number | null
          n_group2?: number | null
          params_hash?: string | null
          run_id?: number | null
          tested?: boolean | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_de_cluster_in_catalogue"
            columns: ["dataset_id", "cluster_id"]
            isOneToOne: false
            referencedRelation: "scrna_clusters"
            referencedColumns: ["dataset_id", "cluster_id"]
          },
          {
            foreignKeyName: "scrna_de_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_de_run_in_same_dataset"
            columns: ["dataset_id", "run_id"]
            isOneToOne: false
            referencedRelation: "scrna_de_runs"
            referencedColumns: ["dataset_id", "id"]
          },
        ]
      }
      scrna_de_genes: {
        Row: {
          dataset_id: number
          de_id: number
          fdr: number
          gene_id: number
          id: number
          log2fc: number | null
          pct_1: number | null
          pct_2: number | null
          pvalue: number
        }
        Insert: {
          dataset_id: number
          de_id: number
          fdr: number
          gene_id: number
          id?: number
          log2fc?: number | null
          pct_1?: number | null
          pct_2?: number | null
          pvalue: number
        }
        Update: {
          dataset_id?: number
          de_id?: number
          fdr?: number
          gene_id?: number
          id?: number
          log2fc?: number | null
          pct_1?: number | null
          pct_2?: number | null
          pvalue?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_de_genes_gene_belongs_to_dataset"
            columns: ["dataset_id", "gene_id"]
            isOneToOne: false
            referencedRelation: "scrna_genes"
            referencedColumns: ["dataset_id", "id"]
          },
          {
            foreignKeyName: "scrna_de_genes_result_in_same_dataset"
            columns: ["dataset_id", "de_id"]
            isOneToOne: false
            referencedRelation: "scrna_de"
            referencedColumns: ["dataset_id", "id"]
          },
        ]
      }
      scrna_de_runs: {
        Row: {
          argo_workflow_name: string | null
          completed_at: string | null
          created_at: string
          dataset_id: number
          error_message: string | null
          id: number
          method: string
          params: Json
          params_hash: string
          requested_by: string | null
          source: string
          status: string
          submitted_at: string | null
        }
        Insert: {
          argo_workflow_name?: string | null
          completed_at?: string | null
          created_at?: string
          dataset_id: number
          error_message?: string | null
          id?: number
          method: string
          params?: Json
          params_hash: string
          requested_by?: string | null
          source: string
          status?: string
          submitted_at?: string | null
        }
        Update: {
          argo_workflow_name?: string | null
          completed_at?: string | null
          created_at?: string
          dataset_id?: number
          error_message?: string | null
          id?: number
          method?: string
          params?: Json
          params_hash?: string
          requested_by?: string | null
          source?: string
          status?: string
          submitted_at?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_de_runs_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_embedding_dataset_members: {
        Row: {
          dataset_id: number
          embedding_id: number
          n_points: number
          ordinal: number
          role: string
        }
        Insert: {
          dataset_id: number
          embedding_id: number
          n_points: number
          ordinal: number
          role: string
        }
        Update: {
          dataset_id?: number
          embedding_id?: number
          n_points?: number
          ordinal?: number
          role?: string
        }
        Relationships: [
          {
            foreignKeyName: "scrna_embedding_dataset_members_dataset_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_embedding_dataset_members_embedding_fkey"
            columns: ["embedding_id"]
            isOneToOne: false
            referencedRelation: "scrna_embeddings"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_embedding_labels: {
        Row: {
          description: string | null
          embedding_id: number
          key: string
          native_dataset_id: number | null
          source_column: string
        }
        Insert: {
          description?: string | null
          embedding_id: number
          key: string
          native_dataset_id?: number | null
          source_column: string
        }
        Update: {
          description?: string | null
          embedding_id?: number
          key?: string
          native_dataset_id?: number | null
          source_column?: string
        }
        Relationships: [
          {
            foreignKeyName: "scrna_embedding_labels_embedding_fkey"
            columns: ["embedding_id"]
            isOneToOne: false
            referencedRelation: "scrna_embeddings"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_embedding_labels_native_member_fkey"
            columns: ["embedding_id", "native_dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_embedding_dataset_members"
            referencedColumns: ["embedding_id", "dataset_id"]
          },
        ]
      }
      scrna_embedding_points: {
        Row: {
          barcode: string
          cell_id: number | null
          dataset_id: number
          embedding_id: number
          facets: Json | null
          ordinal: number
          x: number
          y: number
        }
        Insert: {
          barcode: string
          cell_id?: number | null
          dataset_id: number
          embedding_id: number
          facets?: Json | null
          ordinal: number
          x: number
          y: number
        }
        Update: {
          barcode?: string
          cell_id?: number | null
          dataset_id?: number
          embedding_id?: number
          facets?: Json | null
          ordinal?: number
          x?: number
          y?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_embedding_points_cell_fkey"
            columns: ["dataset_id", "cell_id"]
            isOneToOne: false
            referencedRelation: "scrna_cells"
            referencedColumns: ["dataset_id", "id"]
          },
          {
            foreignKeyName: "scrna_embedding_points_member_fkey"
            columns: ["embedding_id", "dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_embedding_dataset_members"
            referencedColumns: ["embedding_id", "dataset_id"]
          },
        ]
      }
      scrna_embeddings: {
        Row: {
          created_at: string
          created_by: string | null
          description: string | null
          id: number
          ingested_at: string | null
          method: string
          n_points: number
          name: string
          params: Json
          run_name: string | null
          source_checksum: string
          title: string
        }
        Insert: {
          created_at?: string
          created_by?: string | null
          description?: string | null
          id?: number
          ingested_at?: string | null
          method: string
          n_points: number
          name: string
          params?: Json
          run_name?: string | null
          source_checksum: string
          title: string
        }
        Update: {
          created_at?: string
          created_by?: string | null
          description?: string | null
          id?: number
          ingested_at?: string | null
          method?: string
          n_points?: number
          name?: string
          params?: Json
          run_name?: string | null
          source_checksum?: string
          title?: string
        }
        Relationships: []
      }
      scrna_enrichment_runs: {
        Row: {
          annotated_genes: number | null
          annotation_build_id: number
          background_genes: number | null
          created_at: string
          created_by: string
          dataset_id: number
          de_run_id: number
          file_bytes: number | null
          file_path: string
          file_sha256: string | null
          id: number
          params: Json
          ready_at: string | null
          rnaseq_run_id: number | null
          status: string
          term_count: number | null
        }
        Insert: {
          annotated_genes?: number | null
          annotation_build_id: number
          background_genes?: number | null
          created_at?: string
          created_by: string
          dataset_id: number
          de_run_id: number
          file_bytes?: number | null
          file_path: string
          file_sha256?: string | null
          id?: number
          params: Json
          ready_at?: string | null
          rnaseq_run_id?: number | null
          status?: string
          term_count?: number | null
        }
        Update: {
          annotated_genes?: number | null
          annotation_build_id?: number
          background_genes?: number | null
          created_at?: string
          created_by?: string
          dataset_id?: number
          de_run_id?: number
          file_bytes?: number | null
          file_path?: string
          file_sha256?: string | null
          id?: number
          params?: Json
          ready_at?: string | null
          rnaseq_run_id?: number | null
          status?: string
          term_count?: number | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_enrichment_runs_annotation_build_id_fkey"
            columns: ["annotation_build_id"]
            isOneToOne: false
            referencedRelation: "genome_annotation_builds"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_enrichment_runs_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_enrichment_runs_de_run_fkey"
            columns: ["dataset_id", "de_run_id"]
            isOneToOne: false
            referencedRelation: "scrna_de_runs"
            referencedColumns: ["dataset_id", "id"]
          },
          {
            foreignKeyName: "scrna_enrichment_runs_rnaseq_run_id_fkey"
            columns: ["rnaseq_run_id"]
            isOneToOne: false
            referencedRelation: "rnaseq_runs"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_genes: {
        Row: {
          dataset_id: number
          gene_name: string
          gene_number: number
          id: number
        }
        Insert: {
          dataset_id: number
          gene_name: string
          gene_number: number
          id?: number
        }
        Update: {
          dataset_id?: number
          gene_name?: string
          gene_number?: number
          id?: number
        }
        Relationships: [
          {
            foreignKeyName: "scrna_genes_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
        ]
      }
      scrna_genotypes: {
        Row: {
          accession_id: number | null
          construct: string | null
          created_at: string
          dataset_id: number
          id: number
          is_control: boolean
          name: string
          notes: string | null
        }
        Insert: {
          accession_id?: number | null
          construct?: string | null
          created_at?: string
          dataset_id: number
          id?: number
          is_control?: boolean
          name: string
          notes?: string | null
        }
        Update: {
          accession_id?: number | null
          construct?: string | null
          created_at?: string
          dataset_id?: number
          id?: number
          is_control?: boolean
          name?: string
          notes?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "scrna_genotypes_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "scrna_genotypes_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "scrna_datasets"
            referencedColumns: ["id"]
          },
        ]
      }
      species: {
        Row: {
          common_name: string | null
          created_by: string | null
          deleted_at: string | null
          genus: string | null
          id: number
          illustration_path: string | null
          kegg_org: string | null
          species: string | null
        }
        Insert: {
          common_name?: string | null
          created_by?: string | null
          deleted_at?: string | null
          genus?: string | null
          id?: number
          illustration_path?: string | null
          kegg_org?: string | null
          species?: string | null
        }
        Update: {
          common_name?: string | null
          created_by?: string | null
          deleted_at?: string | null
          genus?: string | null
          id?: number
          illustration_path?: string | null
          kegg_org?: string | null
          species?: string | null
        }
        Relationships: []
      }
      translation_candidates: {
        Row: {
          gene_candidate: string | null
          id: number
          translation_candidate: string | null
        }
        Insert: {
          gene_candidate?: string | null
          id?: number
          translation_candidate?: string | null
        }
        Update: {
          gene_candidate?: string | null
          id?: number
          translation_candidate?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "translation_candidates_gene_candidate_fkey"
            columns: ["gene_candidate"]
            isOneToOne: false
            referencedRelation: "gene_candidates"
            referencedColumns: ["gene"]
          },
          {
            foreignKeyName: "translation_candidates_translation_candidate_fkey"
            columns: ["translation_candidate"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      translation_lines: {
        Row: {
          accession_id: number | null
          gene_id: string | null
          id: number
          modification_description: string | null
          name: string | null
        }
        Insert: {
          accession_id?: number | null
          gene_id?: string | null
          id?: number
          modification_description?: string | null
          name?: string | null
        }
        Update: {
          accession_id?: number | null
          gene_id?: string | null
          id?: number
          modification_description?: string | null
          name?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "translation_lines_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "translation_lines_gene_id_fkey"
            columns: ["gene_id"]
            isOneToOne: false
            referencedRelation: "genes"
            referencedColumns: ["gene_id"]
          },
        ]
      }
      translation_project_users: {
        Row: {
          id: number
          translation_project_id: number | null
          user_id: string | null
        }
        Insert: {
          id?: number
          translation_project_id?: number | null
          user_id?: string | null
        }
        Update: {
          id?: number
          translation_project_id?: number | null
          user_id?: string | null
        }
        Relationships: [
          {
            foreignKeyName: "translation_project_users_translation_project_id_fkey"
            columns: ["translation_project_id"]
            isOneToOne: false
            referencedRelation: "translation_projects"
            referencedColumns: ["id"]
          },
        ]
      }
      translation_projects: {
        Row: {
          created_at: string
          id: number
          name: string
          spreadsheet_url: string | null
        }
        Insert: {
          created_at?: string
          id?: number
          name: string
          spreadsheet_url?: string | null
        }
        Update: {
          created_at?: string
          id?: number
          name?: string
          spreadsheet_url?: string | null
        }
        Relationships: []
      }
    }
    Views: {
      cyl_accession_sample_counts: {
        Row: {
          accession_id: number | null
          accession_name: string | null
          plant_count: number | null
          species_id: number | null
          species_name: string | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_dataset_trait_names: {
        Row: {
          dataset_id: number | null
          trait_name: string | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_dataset_traits_dataset_id_fkey"
            columns: ["dataset_id"]
            isOneToOne: false
            referencedRelation: "cyl_datasets"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_experiment_accessions: {
        Row: {
          accession_id: number | null
          accession_name: string | null
          experiment_id: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_pipeline_run_experiments: {
        Row: {
          created_at: string | null
          experiment_id: number | null
          run_id: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_pipeline_run_scans_run_id_fkey"
            columns: ["run_id"]
            isOneToOne: false
            referencedRelation: "cyl_pipeline_runs"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiment_accessions"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_by_experiment_wave"
            referencedColumns: ["experiment_id"]
          },
          {
            foreignKeyName: "cyl_waves_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
      cyl_plant_search: {
        Row: {
          accession_id: number | null
          accession_name: string | null
          experiment_id: number | null
          experiment_name: string | null
          plant_id: number | null
          qr_code: string | null
          species_id: number | null
          species_name: string | null
          wave_id: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_plants_extended: {
        Row: {
          accession_id: number | null
          experiment_description: string | null
          experiment_id: number | null
          experiment_name: string | null
          germ_day: number | null
          germ_day_color: string | null
          plant_id: number | null
          qr_code: string | null
          species_genus: string | null
          species_id: number | null
          species_name: string | null
          species_species: string | null
          wave_id: number | null
          wave_name: string | null
          wave_number: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scan_timeline: {
        Row: {
          count: number | null
          date_scanned: string | null
        }
        Relationships: []
      }
      cyl_scan_trait_names: {
        Row: {
          name: string | null
        }
        Relationships: []
      }
      cyl_scan_traits_latest: {
        Row: {
          scan_id: number | null
          source_id: number | null
          trait_id: number | null
          trait_name: string | null
          value: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_trait_id_fkey"
            columns: ["trait_id"]
            isOneToOne: false
            referencedRelation: "cyl_traits"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scan_traits_source: {
        Row: {
          is_latest: boolean | null
          pipeline_run_id: string | null
          scan_id: number | null
          source_id: number | null
          source_name: string | null
          trait_id: number | null
          trait_name: string | null
          value: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_scan_id_fkey"
            columns: ["scan_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["scan_id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_source_id_fkey"
            columns: ["source_id"]
            isOneToOne: false
            referencedRelation: "cyl_trait_sources"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scan_traits_trait_id_fkey"
            columns: ["trait_id"]
            isOneToOne: false
            referencedRelation: "cyl_traits"
            referencedColumns: ["id"]
          },
        ]
      }
      cyl_scans_extended: {
        Row: {
          accession_id: number | null
          date_scanned: string | null
          experiment_description: string | null
          experiment_id: number | null
          experiment_name: string | null
          germ_day: number | null
          germ_day_color: string | null
          phenotyper_id: number | null
          plant_age_days: number | null
          plant_id: number | null
          qr_code: string | null
          scan_id: number | null
          scanner_id: number | null
          species_genus: string | null
          species_id: number | null
          species_name: string | null
          species_species: string | null
          uploaded_at: string | null
          wave_id: number | null
          wave_name: string | null
          wave_number: number | null
        }
        Relationships: [
          {
            foreignKeyName: "cyl_plants_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_phenotyper_id_fkey"
            columns: ["phenotyper_id"]
            isOneToOne: false
            referencedRelation: "phenotypers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "cyl_scanners"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "cyl_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["scanner_id"]
          },
        ]
      }
      cyl_trait_by_experiment_wave: {
        Row: {
          experiment_id: number | null
          experiment_name: string | null
          max_value: number | null
          mean: number | null
          min_value: number | null
          n: number | null
          std: number | null
          trait_name: string | null
          wave_id: number | null
          wave_number: number | null
        }
        Relationships: []
      }
      cyl_wave_timeline: {
        Row: {
          count: number | null
          date_scanned: string | null
          experiment_name: string | null
          species_name: string | null
          wave_number: number | null
        }
        Relationships: []
      }
      gravi_scan_timeline: {
        Row: {
          count: number | null
          date_scanned: string | null
          experiment_name: string | null
          species_name: string | null
          wave_number: number | null
        }
        Relationships: []
      }
      gravi_scans_extended: {
        Row: {
          accession_id: number | null
          accession_name: string | null
          capture_date: string | null
          custom_note: string | null
          cycle_number: number | null
          experiment_id: number | null
          experiment_name: string | null
          format: string | null
          grid_mode: string | null
          metadata_id: number | null
          phenotyper_id: number | null
          plate_id: string | null
          plate_index: string | null
          resolution: number | null
          scan_id: number | null
          scan_mode: string | null
          scanner_id: number | null
          scanner_name: string | null
          session_id: number | null
          species_genus: string | null
          species_id: number | null
          species_name: string | null
          species_species: string | null
          system_name: string | null
          transplant_date: string | null
          uploaded_at: string | null
          wave_number: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_accession_sample_counts"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plant_search"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_plants_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "cyl_scans_extended"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_experiments_by_cyl_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["species_id"]
          },
          {
            foreignKeyName: "gravi_experiments_species_id_fkey"
            columns: ["species_id"]
            isOneToOne: false
            referencedRelation: "species"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scan_metadata_accession_accession_id_fkey"
            columns: ["accession_id"]
            isOneToOne: false
            referencedRelation: "accessions"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_metadata_id_fkey"
            columns: ["metadata_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_metadata_accession"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_phenotyper_id_fkey"
            columns: ["phenotyper_id"]
            isOneToOne: false
            referencedRelation: "phenotypers"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "gravi_scanners"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_scanner_id_fkey"
            columns: ["scanner_id"]
            isOneToOne: false
            referencedRelation: "recent_phenotypes_by_plate_scanner"
            referencedColumns: ["scanner_id"]
          },
          {
            foreignKeyName: "gravi_scans_session_id_fkey"
            columns: ["session_id"]
            isOneToOne: false
            referencedRelation: "gravi_scan_sessions"
            referencedColumns: ["id"]
          },
        ]
      }
      recent_experiments_by_cyl_scanner: {
        Row: {
          experiment_id: number | null
          experiment_name: string | null
          latest_upload_on_this_scanner_at: string | null
          phenotyper_first_name: string | null
          phenotyper_last_name: string | null
          plant_age_days: number | null
          rank_on_scanner: number | null
          scanner_id: number | null
          scanner_name: string | null
          scientist_name: string | null
          species_common_name: string | null
          species_id: number | null
          wave_id: number | null
          wave_name: string | null
          wave_number: number | null
        }
        Relationships: []
      }
      recent_phenotypes_by_plate_scanner: {
        Row: {
          experiment_id: number | null
          experiment_name: string | null
          latest_upload_on_this_scanner_at: string | null
          phenotyper_first_name: string | null
          phenotyper_last_name: string | null
          plate_id: string | null
          rank_on_scanner: number | null
          scan_mode: string | null
          scanner_id: number | null
          scanner_name: string | null
          scientist_name: string | null
          species_common_name: string | null
          species_id: number | null
          wave_number: number | null
        }
        Relationships: [
          {
            foreignKeyName: "gravi_scans_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_experiments"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gravi_scans_experiment_id_fkey"
            columns: ["experiment_id"]
            isOneToOne: false
            referencedRelation: "gravi_scans_extended"
            referencedColumns: ["experiment_id"]
          },
        ]
      }
    }
    Functions: {
      _check_rnaseq_message: {
        Args: { p_msg_id: number; p_run_id: number }
        Returns: undefined
      }
      _cyl_trait_recipe_presence: {
        Args: { experiment_ids_: number[]; scan_ids_: number[] }
        Returns: {
          experiment_id: number
          has_traits: boolean
          plant_qr_code: string
          recipe_key: string
          scan_id: number
          source_id: number
        }[]
      }
      _genome_object_bytes: { Args: { p_name: string }; Returns: number }
      _own_annotation_build: {
        Args: { p_build_id: number }
        Returns: {
          build: number
          created_at: string
          created_by: string
          file_bytes: number | null
          file_path: string
          file_sha256: string | null
          gene_count: number | null
          id: number
          ready_at: string | null
          source: string
          status: string
          term_count: number | null
          tool_versions: Json
          version_id: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        SetofOptions: {
          from: "*"
          to: "genome_annotation_builds"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      _own_browser_build: {
        Args: { p_build_id: number }
        Returns: {
          build: number
          created_at: string
          created_by: string
          files: Json | null
          folder: string
          gene_count: number | null
          id: number
          ready_at: string | null
          status: string
          tool_versions: Json
          version_id: number
          withdrawn_at: string | null
          withdrawn_reason: string | null
        }
        SetofOptions: {
          from: "*"
          to: "genome_browser_builds"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      _own_enrichment_run: {
        Args: { p_run_id: number }
        Returns: {
          annotated_genes: number | null
          annotation_build_id: number
          background_genes: number | null
          created_at: string
          created_by: string
          dataset_id: number
          de_run_id: number
          file_bytes: number | null
          file_path: string
          file_sha256: string | null
          id: number
          params: Json
          ready_at: string | null
          rnaseq_run_id: number | null
          status: string
          term_count: number | null
        }
        SetofOptions: {
          from: "*"
          to: "scrna_enrichment_runs"
          isOneToOne: true
          isSetofReturn: false
        }
      }
      _settle_cyl_pipeline_run: {
        Args: { p_run_id: number }
        Returns: undefined
      }
      _storage_object_bytes: {
        Args: { p_bucket: string; p_name: string }
        Returns: number
      }
      abandon_genome_annotation_build: {
        Args: { p_build_id: number }
        Returns: boolean
      }
      abandon_genome_browser_build: {
        Args: { p_build_id: number }
        Returns: boolean
      }
      abandon_genome_variant_set: {
        Args: { p_set_id: number }
        Returns: boolean
      }
      abandon_genome_version: {
        Args: { p_version_id: number }
        Returns: boolean
      }
      abandon_scrna_enrichment_run: {
        Args: { p_run_id: number }
        Returns: boolean
      }
      add_genome_browser_genes: {
        Args: { p_build_id: number; p_genes: Json }
        Returns: number
      }
      add_genome_variant_samples: {
        Args: { p_samples: Json; p_set_id: number }
        Returns: number
      }
      add_species: {
        Args: { p_common_name: string; p_genus: string; p_species: string }
        Returns: {
          common_name: string
          genus: string
          id: number
          result: string
          species: string
        }[]
      }
      append_experiment_log: {
        Args: { gene_id: string; new_log: Json }
        Returns: undefined
      }
      assign_partition_numbers: { Args: never; Returns: undefined }
      best_match_per_accession: {
        Args: {
          match_count?: number
          per_accession?: number
          query_uid: string
        }
        Returns: {
          accession_id: number
          accession_name: string
          gene_id: string
          rank_in_accession: number
          similarity: number
          uid: string
        }[]
      }
      bloom_table_row_estimates: {
        Args: { p_tables: string[] }
        Returns: {
          row_estimate: number
          table_name: string
        }[]
      }
      bloom_user_for_email: { Args: { p_email: string }; Returns: string }
      claim_cyl_pipeline_batch: {
        Args: { p_max_reads?: number; p_vt?: number }
        Returns: {
          batch_index: number
          msg_id: number
          run_id: number
          scan_ids: number[]
        }[]
      }
      claim_cyl_video_job: {
        Args: { p_max_reads?: number; p_vt?: number }
        Returns: {
          experiment_id: number
          job_id: string
          msg_id: number
          reads: number
          scan_id: number
        }[]
      }
      claim_gravi_plate_video_job: {
        Args: { p_max_reads?: number; p_vt?: number }
        Returns: {
          experiment_id: number
          job_id: string
          msg_id: number
          plate_id: string
          reads: number
          wave_number: number
        }[]
      }
      claim_rnaseq_run: {
        Args: { p_max_reads?: number; p_vt?: number }
        Returns: {
          msg_id: number
          params: Json
          run_id: number
          run_key: string
          workflow_type: string
        }[]
      }
      close_cyl_pipeline_run_workflow_scans: {
        Args: {
          p_argo_workflow_name: string
          p_error_message: string
          p_run_id: number
        }
        Returns: number
      }
      compare_gene_across_accessions: {
        Args: {
          match_count?: number
          reference_uid?: string
          target_gene_id: string
        }
        Returns: {
          accession_id: number
          accession_name: string
          gene_id: string
          is_reference: boolean
          similarity: number
          uid: string
        }[]
      }
      complete_cyl_pipeline_batch: {
        Args: {
          p_argo_workflow_name: string
          p_batch_index: number
          p_msg_id: number
          p_run_id: number
          p_scan_ids: number[]
        }
        Returns: undefined
      }
      complete_cyl_video_job: {
        Args: { p_job_id: string; p_msg_id: number; p_outcome: string }
        Returns: boolean
      }
      complete_gravi_plate_video_job: {
        Args: { p_job_id: string; p_msg_id: number; p_outcome: string }
        Returns: boolean
      }
      complete_rnaseq_run: {
        Args: {
          p_argo_workflow_name: string
          p_msg_id: number
          p_run_id: number
        }
        Returns: boolean
      }
      compute_cyl_experiment_summary_counts_live: {
        Args: { experiment_id_: number; run_id_: string; source_id_: number }
        Returns: {
          experiment_id: number
          n_plants: number
          n_traits: number
        }[]
      }
      create_cyl_dataset: {
        Args: {
          experiment_id: number
          name: string
          qc_set_name: Json
          recipe_key?: string
          timepoints: Json
          trait_source_id: number
        }
        Returns: undefined
      }
      custom_access_token_hook: { Args: { event: Json }; Returns: Json }
      cyl_backfill_trait_source_recipe_identity: {
        Args: never
        Returns: number
      }
      cyl_experiment_search: {
        Args: { p_limit?: number; p_query: string; p_species?: string }
        Returns: {
          created_at: string
          id: number
          name: string
          species_id: number
          species_name: string
        }[]
      }
      cyl_plant_search_navigate: { Args: { p_text: string }; Returns: Json }
      cyl_plant_search_query: {
        Args: {
          p_accession_ids?: number[]
          p_barcodes?: string[]
          p_experiment_ids?: number[]
          p_limit?: number
          p_species_ids?: number[]
        }
        Returns: Json
      }
      cyl_trait_recipe_key_v1: { Args: { metadata: Json }; Returns: string }
      cyl_trait_recipe_payload_v1: { Args: { metadata: Json }; Returns: Json }
      enqueue_cyl_pipeline_batch: {
        Args: { p_batch_index: number; p_run_id: number; p_scan_ids: number[] }
        Returns: number
      }
      enqueue_cyl_video: {
        Args: {
          p_experiment_id: number
          p_requested_by?: string
          p_scan_id: number
        }
        Returns: {
          created: boolean
          job_id: string
        }[]
      }
      enqueue_gravi_plate_video: {
        Args: {
          p_experiment_id: number
          p_plate_id: string
          p_requested_by?: string
          p_wave_number?: number
        }
        Returns: {
          created: boolean
          job_id: string
        }[]
      }
      fail_cyl_pipeline_batch: {
        Args: {
          p_batch_index: number
          p_error: string
          p_msg_id: number
          p_run_id: number
          p_scan_ids: number[]
        }
        Returns: undefined
      }
      fail_cyl_pipeline_run_scans_without_result: {
        Args: { p_argo_workflow_name: string; p_error_message?: string }
        Returns: number
      }
      fail_cyl_video_job: {
        Args: {
          p_error: string
          p_error_code: string
          p_job_id: string
          p_msg_id: number
        }
        Returns: boolean
      }
      fail_gravi_plate_video_job: {
        Args: {
          p_error: string
          p_error_code: string
          p_job_id: string
          p_msg_id: number
        }
        Returns: boolean
      }
      fail_rnaseq_run: {
        Args: { p_message: string; p_msg_id: number; p_run_id: number }
        Returns: boolean
      }
      finish_genome_annotation_build: {
        Args: {
          p_build_id: number
          p_file_bytes: number
          p_file_sha256: string
          p_gene_count: number
          p_term_count: number
        }
        Returns: number
      }
      finish_genome_browser_build: {
        Args: { p_build_id: number; p_files: Json; p_gene_count: number }
        Returns: number
      }
      finish_genome_variant_set: {
        Args: {
          p_files: Json
          p_sample_count: number
          p_set_id: number
          p_variant_count: number
        }
        Returns: number
      }
      finish_genome_version: {
        Args: {
          p_fasta_bytes: number
          p_fasta_sha256: string
          p_gtf_bytes: number
          p_gtf_sha256: string
          p_version_id: number
        }
        Returns: number
      }
      finish_scrna_enrichment_run: {
        Args: {
          p_annotated_genes: number
          p_background_genes: number
          p_file_bytes: number
          p_file_sha256: string
          p_run_id: number
          p_term_count: number
        }
        Returns: undefined
      }
      genome_browser_build_roles: {
        Args: never
        Returns: {
          basename: string
          role: string
        }[]
      }
      genome_browser_files_ok: { Args: { p_files: Json }; Returns: boolean }
      genome_variant_files_ok: { Args: { p_files: Json }; Returns: boolean }
      genome_name_ok: { Args: { p_name: string }; Returns: boolean }
      get_experiment_summary_counts: {
        Args: { experiment_id_?: number; run_id_?: string; source_id_?: number }
        Returns: {
          experiment_id: number
          n_plants: number
          n_traits: number
          n_traits_updated_at: string
        }[]
      }
      get_experiment_traits: {
        Args: {
          experiment_id_: number
          recipe_key_?: string
          run_id_?: string
          scan_ids_?: number[]
          source_id_?: number
        }
        Returns: {
          accession_name: string
          date_scanned: string
          germ_day: number
          plant_age_days: number
          plant_id: number
          plant_qr_code: string
          recipe_key: string
          scan_id: number
          source_id: number
          trait_name: string
          trait_value: number
          wave_number: number
        }[]
      }
      get_orthogroup_info: {
        Args: { query_protein_uid: string; result_protein_uids: string[] }
        Returns: {
          orthogroup: string
          protein_uid: string
          shared_with_query: boolean
        }[]
      }
      get_scan_traits: {
        Args: {
          experiment_id_: number
          run_id_?: string
          source_id_?: number
          trait_name_: string
        }
        Returns: {
          accession_name: string
          date_scanned: string
          germ_day: number
          plant_age_days: number
          plant_id: number
          plant_qr_code: string
          scan_id: number
          trait_name: string
          trait_value: number
          wave_number: number
        }[]
      }
      get_scans_without_videos: {
        Args: never
        Returns: {
          id: number
        }[]
      }
      get_trait_recipe_coverage: {
        Args: {
          experiment_ids_?: number[]
          recipe_key_?: string
          scan_ids_?: number[]
        }
        Returns: {
          available_recipes: string[]
          experiment_id: number
          plant_qr_code: string
          recipe_key: string
          scan_id: number
          source_id: number
          status: string
        }[]
      }
      get_unique_categories: {
        Args: never
        Returns: {
          category: string
        }[]
      }
      gravi_experiment_search: {
        Args: { p_limit?: number; p_query: string; p_species?: string }
        Returns: {
          created_at: string
          id: number
          name: string
          species_id: number
          species_name: string
          system_name: string
        }[]
      }
      insert_cyl_qc_codes: { Args: { qc_codes: Json }; Returns: undefined }
      insert_cyl_result_envelope: {
        Args: { envelope: Json; p_argo_workflow_name?: string }
        Returns: Json
      }
      insert_gravi_image: {
        Args: {
          accession_name?: string
          capture_date_: string
          custom_note_?: string
          cycle_number_?: number
          experiment_name: string
          format_: string
          grid_mode_: string
          metadata_id_?: number
          phenotyper_email: string
          phenotyper_name: string
          plate_barcode_: string
          plate_index_: string
          resolution_: number
          scanner_name: string
          scientist_email: string
          scientist_name: string
          session_id_?: number
          species_common_name: string
          system_name_?: string
          transplant_date_?: string
          wave_number_?: number
        }
        Returns: number
      }
      insert_gravi_scan_metadata: {
        Args: {
          accession_name_: string
          custom_note_?: string
          plate_id_: string
          sections_?: Json
          transplant_date_?: string
          wave_number_?: number
        }
        Returns: number
      }
      insert_gravi_scan_session: {
        Args: {
          accession_name?: string
          actual_duration_seconds_?: number
          cancelled_?: boolean
          completed_at_?: string
          duration_seconds_?: number
          experiment_name: string
          interval_seconds_?: number
          phenotyper_email: string
          phenotyper_name: string
          scan_mode_?: string
          scientist_email: string
          scientist_name: string
          species_common_name: string
          system_name_?: string
          total_cycles_?: number
        }
        Returns: number
      }
      insert_image: {
        Args: {
          accession_name: string
          date_scanned_: string
          device_name: string
          experiment: string
          frame_number_: number
          germ_day: number
          germ_day_color: string
          plant_age_days: number
          plant_qr_code: string
          species_common_name: string
          wave_number: number
        }
        Returns: number
      }
      insert_image_v2_0: {
        Args: {
          accession_name: string
          date_scanned_: string
          device_name: string
          experiment: string
          frame_number_: number
          germ_day: number
          germ_day_color: string
          phenotyper_email: string
          phenotyper_name: string
          plant_age_days: number
          plant_qr_code: string
          scientist_email: string
          scientist_name: string
          species_common_name: string
          wave_number: number
        }
        Returns: number
      }
      insert_image_v3_0: {
        Args: {
          accession_name: string
          brightness: number
          contrast: number
          date_scanned_: string
          device_name: string
          experiment: string
          exposure_time: number
          frame_number_: number
          gain: number
          gamma: number
          germ_day: number
          germ_day_color: string
          num_frames: number
          phenotyper_email: string
          phenotyper_name: string
          plant_age_days: number
          plant_qr_code: string
          scientist_email: string
          scientist_name: string
          seconds_per_rot: number
          species_common_name: string
          wave_number: number
        }
        Returns: number
      }
      knn_search_esm2: {
        Args: { match_count?: number; query_uid: string }
        Returns: {
          gene_id: string
          similarity: number
          species: string
          uid: string
        }[]
      }
      knn_search_esm3: {
        Args: { match_count?: number; query_uid: string }
        Returns: {
          accession_id: number
          accession_name: string
          gene_id: string
          similarity: number
          uid: string
        }[]
      }
      link_rnaseq_run_dataset: {
        Args: { p_dataset_id: number; p_run_id: number }
        Returns: number
      }
      link_scrna_dataset_genome: {
        Args: { p_dataset_id: number; p_version_id: number }
        Returns: undefined
      }
      list_experiment_trait_sources: {
        Args: { experiment_id_: number }
        Returns: {
          pipeline_run_id: string
          source_id: number
          source_name: string
        }[]
      }
      list_trait_recipes: {
        Args: { experiment_ids_?: number[]; scan_ids_?: number[] }
        Returns: {
          definition: Json
          is_default: boolean
          n_scans: number
          newest_source_id: number
          recipe_key: string
          recipe_key_version: number
          recipe_kind: string
        }[]
      }
      mark_all_cyl_experiment_trait_count_changes: {
        Args: never
        Returns: undefined
      }
      may_upload_annotation_file: { Args: { p_name: string }; Returns: boolean }
      may_upload_browser_file: { Args: { p_name: string }; Returns: boolean }
      may_upload_variant_file: { Args: { p_name: string }; Returns: boolean }
      may_upload_enrichment_file: { Args: { p_name: string }; Returns: boolean }
      member_may_upload_genome_file: {
        Args: { p_name: string; p_owner_id: string }
        Returns: boolean
      }
      record_bloommcp_usage: {
        Args: { p_action: string; p_identity: string }
        Returns: undefined
      }
      record_cyl_pipeline_workflow_phase: {
        Args: {
          p_argo_workflow_name: string
          p_phase: string
          p_run_id: number
        }
        Returns: boolean
      }
      record_cyl_scan_video: {
        Args: { p_frames: number; p_path: string; p_scan_id: number }
        Returns: undefined
      }
      record_gravi_plate_video: {
        Args: {
          p_duration_seconds: number
          p_experiment_id: number
          p_file_hash: string
          p_file_size_bytes: number
          p_fps: number
          p_frame_count: number
          p_object_path: string
          p_plate_id: string
          p_wave_number: number
        }
        Returns: undefined
      }
      refresh_changed_cyl_experiment_trait_counts: {
        Args: never
        Returns: undefined
      }
      refresh_cyl_experiment_trait_counts: { Args: never; Returns: undefined }
      report_cyl_video_progress: {
        Args: {
          p_frames_done?: number
          p_frames_total?: number
          p_job_id: string
          p_msg_id: number
          p_stage: string
          p_vt?: number
        }
        Returns: boolean
      }
      report_gravi_plate_video_progress: {
        Args: {
          p_frames_done?: number
          p_frames_total?: number
          p_job_id: string
          p_msg_id: number
          p_stage: string
          p_vt?: number
        }
        Returns: boolean
      }
      request_scrna_cellranger_run: {
        Args: {
          p_chemistry?: string
          p_fastq_files?: Json
          p_fastq_url?: string
          p_genome_version_id?: number
          p_metadata?: Json
          p_reference: string
          p_requested_by: string
          p_sample: string
          p_sra_runs?: string[]
        }
        Returns: number
      }
      rnaseq_run_requesters: {
        Args: { p_run_ids: number[] }
        Returns: {
          email: string
          run_id: number
        }[]
      }
      scrna_cell_arrays: {
        Args: { ds_id: number }
        Returns: {
          cluster_ordinal: number
          facets: Json
          genotype: string
          replicate: string
          x: number
          y: number
        }[]
      }
      scrna_embedding_arrays: {
        Args: { emb_id: number }
        Returns: {
          cell_id: number[]
          member_ordinal: number[]
          x: number[]
          y: number[]
        }[]
      }
      scrna_embedding_label_codes: {
        Args: { emb_id: number; label_key: string }
        Returns: {
          codes: number[]
          levels: string[]
        }[]
      }
      scrna_embedding_point_labels_ok: {
        Args: { facets: Json }
        Returns: boolean
      }
      scrna_facets_are_flat_text: { Args: { facets: Json }; Returns: boolean }
      scrna_gene_search: {
        Args: { ds_id: number; lim?: number; q: string }
        Returns: {
          gene_name: string
        }[]
      }
      search_accession_genes: {
        Args: {
          filter_accession_id?: number
          max_results?: number
          partial_id: string
        }
        Returns: {
          accession_id: number
          accession_name: string
          gene_id: string
          uid: string
        }[]
      }
      search_genes: {
        Args: { max_results?: number; partial_id: string }
        Returns: {
          gene_id: string
          species: string
          uid: string
        }[]
      }
      show_limit: { Args: never; Returns: number }
      show_trgm: { Args: { "": string }; Returns: string[] }
      soft_delete: {
        Args: { target_id: number; target_table: string }
        Returns: undefined
      }
      start_genome_annotation_build: {
        Args: { p_source: string; p_tool_versions?: Json; p_version_id: number }
        Returns: {
          build: number
          build_id: number
          file_path: string
        }[]
      }
      start_genome_browser_build: {
        Args: { p_tool_versions?: Json; p_version_id: number }
        Returns: {
          build: number
          build_id: number
          folder: string
        }[]
      }
      start_genome_variant_set: {
        Args: {
          p_citation?: string
          p_cli_version: string
          p_description?: string
          p_doi?: string
          p_filters: Json
          p_name: string
          p_source_url?: string
          p_version_id: number
        }
        Returns: {
          folder: string
          set_number: number
          variant_set_id: number
        }[]
      }
      start_genome_version: {
        Args: {
          p_annotation?: string
          p_assembly?: string
          p_description?: string
          p_genome: string
          p_notes?: string
          p_source_url?: string
          p_species_id?: number
        }
        Returns: {
          fasta_path: string
          gtf_path: string
          version: number
          version_id: number
        }[]
      }
      start_scrna_enrichment_run: {
        Args: {
          p_annotation_build_id: number
          p_dataset_id: number
          p_de_run_id: number
          p_params: Json
          p_rnaseq_run_id?: number
        }
        Returns: {
          file_path: string
          run_id: number
        }[]
      }
      update_cyl_pipeline_run_status: {
        Args: {
          p_done_count?: number
          p_failed_count?: number
          p_run_id: number
          p_status: string
        }
        Returns: undefined
      }
      update_rnaseq_run_status: {
        Args: {
          p_current_step: string
          p_exit_code: number
          p_message: string
          p_run_id: number
          p_status: string
          p_step_pods: Json
        }
        Returns: boolean
      }
      withdraw_genome_annotation_build: {
        Args: { p_build_id: number; p_reason: string }
        Returns: undefined
      }
      withdraw_genome_browser_build: {
        Args: { p_build_id: number; p_reason: string }
        Returns: undefined
      }
      withdraw_genome_variant_set: {
        Args: { p_reason: string; p_set_id: number }
        Returns: undefined
      }
      workflows_may_load_scrna_dataset: {
        Args: { p_dataset_id: number }
        Returns: boolean
      }
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  graphql_public: {
    Enums: {},
  },
  public: {
    Enums: {},
  },
} as const

