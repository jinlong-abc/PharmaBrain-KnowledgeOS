# 银层表结构速查

> 27 个数据库，共 ~80 张表。供设计金层时交叉引用使用。

---

## uniprot.db
```
proteins:      accession, entry_type, gene_name, protein_name, organism, ec_number,
               sequence, seq_length, mass_dalton, version_tag, updated_at
annotations:   id, accession, type, value
xrefs:         id, accession, db_name, external_id, properties
features:      id, accession, type, description, start_pos, end_pos
```

## go.db
```
terms:               go_id, name, namespace, definition, is_obsolete, version_tag
term_relations:      child_id, parent_id, relation_type
protein_annotations: id, uniprot_acc, go_id, evidence_code, aspect, is_not,
                     qualifier, assigned_by, version_tag
```

## kegg.db
```
pathways:      kegg_id, name, description, class, subclass
pathway_genes: pathway_id, gene_id
genes:         kegg_gene_id, gene_symbol, definition
gene_xrefs:    kegg_gene_id, db_name, external_id
compounds:     kegg_id, name
drugs:         kegg_id, name
```

## chembl.db
```
compounds:        chembl_id, pref_name, max_phase, molecule_type,
                  canonical_smiles, standard_inchi_key
targets:          chembl_id, pref_name, target_type, organism, tax_id
target_uniprot:   target_chembl_id, uniprot_accession, component_type
activities:       activity_id, molecule_chembl_id, target_chembl_id, assay_chembl_id,
                  doc_chembl_id, standard_type, standard_relation, standard_value,
                  standard_units, confidence_score, data_validity_comment
drug_indications: drugind_id, molecule_chembl_id, max_phase_for_ind,
                  mesh_id, mesh_heading, efo_id, efo_term
nct_to_chembl:    nct_id, molecule_chembl_id, drugind_id, mesh_heading, efo_term
```

## opentargets.db
```
targets:         ensembl_id, symbol, biotype, description, approved_name
diseases:        disease_id, name, description, therapeutic_areas, parents
drug_mechanisms: chembl_id, drug_name, target_id, action_type, mechanism_of_action
associations:    target_id, disease_id, overall_score, genetic_score, somatic_score,
                 drug_score, literature_score, rna_score, animal_score
evidence:        target_id, disease_id, datasource_id, score, pmids, extra
```

## reactome.db
```
pathways:          pathway_id, name, is_disease, summation
pathway_relations: parent_id, child_id
protein_pathways:  uniprot_acc, pathway_id, evidence_code
gene_pathways:     ensembl_id, pathway_id, evidence_code
pathway_go_terms:  pathway_id, go_id
```

## clinvar.db
```
variants:           variation_id, name, variant_type, gene_symbol, ncbi_gene_id,
                    chromosome, pos_start, pos_stop, ref_allele, alt_allele, rs_id,
                    origin, review_status, review_stars, num_submitters,
                    last_evaluated, variant_type_std
variant_conditions: variation_id, condition_name, condition_id, condition_source,
                    clinical_significance, clinsig_simple
variant_citations:  variation_id, pmid
```

## bindingdb.db
```
ligands:      inchi_key, smiles, name, pubchem_cid, chembl_id
targets:      uniprot_id, target_name, organism
measurements: measurement_id, ligand_inchi_key, target_uniprot, assay_type,
              value_nm, value_unit, value_qualifier, ph, temp_c, pmid, doi, data_source
```

## string.db
```
proteins:        string_id, preferred_name, protein_size, annotation
protein_aliases: string_id, alias, source
interactions:    protein_a, protein_b, combined_score,
                 score_neighborhood, score_neighborhood_tr, score_fusion,
                 score_cooccurrence, score_homology,
                 score_coexpression, score_coexpression_tr,
                 score_experiments, score_experiments_tr,
                 score_database, score_database_tr,
                 score_textmining, score_textmining_tr
```

## unichem.db
```
sources: src_id, name, name_long, description
xrefs:   uci, src_id, external_id, assignment
```

## ontology.db
```
terms:     term_id, source, name, definition, is_obsolete, version_tag
hierarchy: child_id, parent_id, relation_type
synonyms:  term_id, synonym, scope
xrefs:     term_id, xref_id
```

## gwas.db
```
traits:       efo_id, trait_name, uri
studies:      pubmed_id, first_author, pub_date, journal, title, sample_size, platform
associations: assoc_id, pubmed_id, trait_name
```

## drugcentral.db
```
drugs:                    struct_id, name, cas_rn, smiles, inchi, inchikey,
                          mw, logp, formula, inn_id
drug_target_interactions: id, struct_id, target_id, gene, uniprot_id,
                          act_type, act_value, act_unit, moa, moa_ref,
                          action_type, organism
indications:              id, struct_id, concept_name, umls_cui, snomed_cid,
                          snomed_name, concept_id, relationship
adverse_events:           id, struct_id, meddra_term, meddra_code,
                          llr, llr_threshold, drug_ae, case_count, subgroup
pharmacology:             id, struct_id, property_type, property_value,
                          reference_type, reference_id
xrefs:                    id, struct_id, id_type, identifier
```

## sider.db
```
drugs:            cid
side_effects:     id, cid, umls_cui_drug, meddra_cui, meddra_name
side_effect_freq: id, cid, meddra_cui, meddra_name,
                  freq_lower, freq_upper, placebo_freq, freq_description
indications:      id, cid, umls_cui_drug, concept_name, meddra_cui, detection_method
```

## pdb.db
```
entries:       pdb_id, title, deposited_date, resolution, method, entry_type, organism_raw
chain_uniprot: id, pdb_id, chain_id, uniprot_id, res_beg, res_end, sp_beg, sp_end
ligands:       ccd_id, name, formula, formula_weight, smiles, inchi, inchikey, component_type
entry_ligands: id, pdb_id, ccd_id
```

## depmap.db
```
cell_lines:      model_id, ccle_name, cell_line_name, primary_disease,
                 lineage, lineage_subtype, msi_status, growth_pattern
gene_effect:     id, model_id, gene_symbol, entrez_id, effect_score
gene_dependency: id, model_id, gene_symbol, entrez_id, probability
gene_expression: id, model_id, gene_symbol, entrez_id, tpm_log1p
```

## clinicaltrials.db
```
studies:       nct_id, brief_title, overall_status, phase, study_type,
               enrollment, start_date, completion_date, last_updated
interventions: id, nct_id, intervention_type, name, name_lower, description
conditions:    id, nct_id, name, downcase_name
mesh_terms:    id, nct_id, mesh_category, mesh_term, downcase_mesh_term
```

## pubchem.db
```
compounds:         cid, inchikey, preferred_name
synonyms:          id, cid, name, name_lower
mesh_pharmacology: cid, mesh_heading, mesh_heading_lower
```

## therasabdab.db
```
antibodies: id, inn_name, inn_name_lower, format, heavy_chain_isotype,
            light_chain_isotype, source_species, highest_phase, est_status,
            conditions_approved, conditions_active, target_raw, year_recommended
sequences:  id, antibody_id
targets:    id, antibody_id
structures: id, antibody_id
```

## sabdab.db
```
structures:  pdb_id, deposition_date, resolution_a, r_free, r_factor,
             method, compound, short_header, scfv, engineered, pmid
chain_pairs: id, pdb_id
antigens:    id, chain_pair_id
affinities:  id, chain_pair_id
```

## imgt.db
```
germline_genes: id, allele, gene, gene_family, chain_type, region, functional,
                nt_sequence, nt_gapped, nt_length, imgt_accession, source_file
```

## protacdb.db
```
protacs:                 protac_id, name, smiles, inchikey, inchi, mw, xlogp3, tpsa,
                         hba, hbd, rotatable_bonds, heavy_atoms, ring_count, formula, source_file
protac_bioactivities:    id, protac_id, uniprot_id, target_name, e3_ligase, pdb_id,
                         dc50_nm, dmax_pct, ic50_target_nm, ec50_target_nm, kd_target_nm,
                         ic50_e3_nm, kd_e3_nm, ic50_cellular_nm, ec50_cellular_nm,
                         pampa_papp, caco2_a2b_papp, article_doi, source_file
warheads:                warhead_id, name, smiles, inchikey, inchi, mw, formula,
                         pubchem_cid, chembl_id, bindingdb_id, source_file
warhead_bioactivities:   id, warhead_id, uniprot_id, target_name,
                         ic50_nm, ec50_nm, kd_nm, ki_nm, article_doi, source_file
e3_ligands:              e3_id, name, smiles, inchikey, inchi, mw, formula,
                         pubchem_cid, chembl_id, bindingdb_id, source_file
e3_ligand_bioactivities: id, e3_id, uniprot_id, target_name,
                         ic50_nm, ec50_nm, kd_nm, ki_nm, article_doi, source_file
linkers:                 linker_id, smiles, smiles_r, inchikey, inchi, mw, xlogp3, tpsa,
                         hba, hbd, rotatable_bonds, heavy_atoms, ring_count, formula, source_file
```

## tpddb.db
```
tpd_compounds:      tpd_id, tpd_name, synonyms, smiles, formula, degrader_type,
                    subtype, target_symbol, target_id, ligase, source, version_tag
tpd_bioactivities:  id, tpd_id, degrader_type, activity_type, target_symbols,
                    target_ids, cell_line, activity_raw, activity_value,
                    activity_unit, semi_quant, version_tag
tpd_diseases:       id, tpd_id, disease_name, icd11_code, orphanet_id, version_tag
tpd_pdb_structures: id, tpd_id, pdb_id, description, version_tag
```

## covbinderinpdb.db
```
cov_structures:    pdb_id, resolution_a, method, version_tag
cov_modifications: id, pdb_id, chain_id, target_uniprot, target_gene, residue_type,
                   residue_number, ccd_code, warhead_class, modification_type, version_tag
cov_binders:       ccd_code, name, smiles, inchikey, reactive_group, mechanism, version_tag
```

## camp.db
```
amp_sequences:  camp_id, name, sequence, length, source_organism, is_synthetic,
                pubmed_id, validated, comment, version_tag
amp_activities: id, camp_id, activity_type, gram_nature, target_info,
                hemolytic_info, version_tag
```

## dramp.db
```
dramp_sequences: dramp_id, sequence, length, name, uniprot, family, gene, source,
                 activity, pdb_id, hemolytic_activity, linear_cyclic,
                 cytotoxicity, pubmed_id, version_tag
dramp_patents:   id, dramp_id, sequence, length, name, source, activity,
                 patent_no, patent_type, pub_date, title, version_tag
dramp_stability: id, dramp_id, sequence, name, half_life, stab_type,
                 assay, activity, version_tag
```

## adcdb.db
```
adcs:              adc_id, adc_name, brand_name, drug_status, approval_info, dar,
                   antibody_id, antigen_id, payload_id, linker_id, payload_target_id,
                   organizations, synonyms, drugbank_id, pubchem_sid, source_file
antibodies:        antibody_id, name, subtype, heavy_chain_seq, light_chain_seq,
                   chembl_id, source_file
payloads:          payload_id, name, mechanism, mol_formula, mol_weight,
                   pubchem_cid, inchikey, logp, source_file
linkers:           linker_id, name, linker_type, cleavable, inchikey, pubchem_cid, source_file
antigens:          antigen_id, name, gene_name, ncbi_gene_id, uniprot_id,
                   protein_family, aa_sequence, source_file
payload_targets:   target_id, name, gene_name, ncbi_gene_id, uniprot_id, source_file
adc_indications:   id, adc_id, indication, indication_lower, clinical_status
adc_bioactivities: id, adc_id, assay_type, cell_line, value_text, value_num,
                   unit, nct_number, source_file
```

---

## 主要跨库连接键

| 键 | 出现在 |
|----|--------|
| **uniprot_accession** | uniprot.proteins · go.protein_annotations · chembl.target_uniprot · reactome.protein_pathways · bindingdb.targets · string.proteins · pdb.chain_uniprot · drugcentral.drug_target_interactions · covbinderinpdb.cov_modifications · adcdb.antigens/payload_targets · protacdb.protac_bioactivities/warhead_bioactivities · tpddb.tpd_compounds · dramp.dramp_sequences |
| **inchikey** | chembl.compounds · bindingdb.ligands · pubchem.compounds · pdb.ligands · drugcentral.drugs · protacdb.protacs/warheads · covbinderinpdb.cov_binders · adcdb.payloads/linkers |
| **chembl_id (化合物)** | chembl.compounds · unichem.xrefs · drugcentral.xrefs · bindingdb.ligands · adcdb.antibodies |
| **pubchem_cid** | pubchem.compounds · sider.drugs · bindingdb.ligands · protacdb.warheads/e3_ligands · adcdb.payloads |
| **pdb_id** | pdb.entries · pdb.chain_uniprot · sabdab.structures · covbinderinpdb.cov_structures · tpddb.tpd_pdb_structures · protacdb.protac_bioactivities |
| **ccd_code (配体)** | pdb.ligands · covbinderinpdb.cov_binders · covbinderinpdb.cov_modifications |
| **go_id** | go.terms · go.protein_annotations · reactome.pathway_go_terms |
| **efo_id / disease_id** | ontology.terms · gwas.traits · opentargets.diseases · chembl.drug_indications |
| **nct_id** | clinicaltrials.studies · chembl.nct_to_chembl · adcdb.adc_bioactivities |
| **pmid** | bindingdb.measurements · clinvar.variant_citations · gwas.studies · dramp.dramp_sequences · camp.amp_sequences |
