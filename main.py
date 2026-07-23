"""
BioMed Lakehouse — 流水线入口

用法：
  python main.py                        # 正常运行（幂等，已有数据则跳过）
  python main.py --version 2026_03      # 指定版本标签
  python main.py --force-silver         # 强制重建银层（表结构变更后使用）

当前已接入数据源：
  - UniProt SwissProt Human（~2 万条蛋白质）
  - GO 本体 + 人类蛋白注释
  - KEGG 通路 + 基因 + 化合物 + 药物
  - ChEMBL（化合物 + 靶点 + 活性 + 适应症）
  - Open Targets（靶点↔疾病关联 + 遗传/临床证据）
  - Reactome（通路层级 + 蛋白/基因注释 + GO交叉引用）
  - ClinVar（变异致病性 + 变异×疾病关联 + 变异引用文献）
  - BindingDB（化合物↔靶点结合亲和力：Ki/IC50/Kd/EC50）
  - STRING（蛋白质↔蛋白质相互作用网络，7 类子评分）
  - UniChem（跨库化合物 ID 映射：ChEMBL↔ChEBI↔PubChem↔DrugBank 等）
  - Disease Ontology（EFO + MONDO + MeSH 统一疾病/表型本体层）
  - GWAS Catalog（群体 GWAS 关联，rsID↔性状↔EFO，补充 ClinVar 遗传证据）
  - DrugCentral（已上市药物 MoA + 适应症 + FAERS 不良事件 + PK 属性）
  - SIDER（说明书副作用 + 量化频率 + 官方适应症，与DrugCentral构成安全性双视角）
  - PDB（结构索引 + SIFTS chain→UniProt + 配体字典，3D结构与药化数据桥接）
  - DepMap（细胞系 CRISPR 依赖性 + 基因表达，癌种脆弱性谱）
  - ClinicalTrials（AACT 临床试验元数据 + 药物干预 + MeSH 分类）
  - PubChem（CID→InChIKey/同义词/MeSH，跨库名称解析枢纽）
  - TherapeuticAbDb / Thera-SAbDab（治疗性抗体序列/CDR/结构/靶点）
  - IMGT（免疫球蛋白/TCR 种系基因序列，V/D/J/C 分类）
  - SAbDab（抗体×抗原 PDB 结构注释，CDR/VH/VL 序列）
  - PROTAC-DB 3.0（PROTAC + 弹头 + E3配体 + Linker + 活性）
  - TPDdb（MolecularGlue/PROTAC/LYTAC 等靶向蛋白降解剂 + 活性 + 疾病）
  - CovBinderInPDB（PDB 中共价修饰结构 + 共价配体 + UniProt 映射）
  - CAMP / CAMPR4（抗菌肽序列 + 活性 + 来源，天然/合成双覆盖）
  - DRAMP 3.0（抗菌肽通用/专利/稳定性数据，含半衰期）
  - ADCdb（抗体偶联药物：ADC + 抗体 + 载药 + Linker + 靶点 + 适应症）

待接入：
  - （完整）
"""
import argparse
import sys
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.uniprot.bronze import UniProtBronze
from adapters.uniprot.silver import UniProtSilver
from adapters.go.bronze import GOBronze
from adapters.go.silver import GOSilver
from adapters.kegg.bronze import KEGGBronze
from adapters.kegg.silver import KEGGSilver
from adapters.chembl.bronze import ChEMBLBronze
from adapters.chembl.silver import ChEMBLSilver
from adapters.opentargets.bronze import OpenTargetsBronze
from adapters.opentargets.silver import OpenTargetsSilver
from adapters.reactome.bronze import ReactomeBronze
from adapters.reactome.silver import ReactomeSilver
from adapters.clinvar.bronze import ClinVarBronze
from adapters.clinvar.silver import ClinVarSilver
from adapters.bindingdb.bronze import BindingDBBronze
from adapters.bindingdb.silver import BindingDBSilver
from adapters.string.bronze import StringBronze
from adapters.string.silver import StringSilver
from adapters.unichem.bronze import UniChemBronze
from adapters.unichem.silver import UniChemSilver
from adapters.ontology.bronze import OntologyBronze
from adapters.ontology.silver import OntologySilver
from adapters.gwas.bronze import GWASBronze
from adapters.gwas.silver import GWASSilver
from adapters.drugcentral.bronze import DrugCentralBronze
from adapters.drugcentral.silver import DrugCentralSilver
from adapters.sider.bronze import SIDERBronze
from adapters.sider.silver import SIDERSilver
from adapters.pdb.bronze import PDBBronze
from adapters.pdb.silver import PDBSilver
from adapters.depmap.bronze import DepMapBronze
from adapters.depmap.silver import DepMapSilver
from adapters.clinicaltrials.bronze import ClinicalTrialsBronze
from adapters.clinicaltrials.silver import ClinicalTrialsSilver
from adapters.pubchem.bronze import PubChemBronze
from adapters.pubchem.silver import PubChemSilver
from adapters.therasabdab.bronze import TheraSAbDabBronze
from adapters.therasabdab.silver import TheraSAbDabSilver
from adapters.imgt.bronze import IMGTBronze
from adapters.imgt.silver import IMGTSilver
from adapters.sabdab.bronze import SAbDabBronze
from adapters.sabdab.silver import SAbDabSilver
from adapters.protacdb.bronze import PRORACDBBronze
from adapters.protacdb.silver import PRORACDBSilver
from adapters.tpddb.bronze import TPDdbBronze
from adapters.tpddb.silver import TPDdbSilver
from adapters.covbinderinpdb.bronze import CovBinderInPDBBronze
from adapters.covbinderinpdb.silver import CovBinderInPDBSilver
from adapters.camp.bronze import CAMPBronze
from adapters.camp.silver import CAMPSilver
from adapters.dramp.bronze import DRAMPBronze
from adapters.dramp.silver import DRAMPSilver
from adapters.adcdb.bronze import ADCdbBronze
from adapters.adcdb.silver import ADCdbSilver


def run(version_tag: str, force_silver: bool = False, reviewed_only: bool = True):
    log = get_logger("pipeline")

    log.info("=" * 55)
    log.info(f"  BioMed Lakehouse  |  version={version_tag}")
    log.info("=" * 55)
    t0 = time.time()

    # ------------------------------------------------------------------ #
    # UniProt                                                              #
    # ------------------------------------------------------------------ #
    log.info("[UniProt] ▶ 铜层")
    bronze = UniProtBronze(RAW_DIR, log)
    files = bronze.run(version_tag)

    log.info("[UniProt] ▶ 银层")
    silver = UniProtSilver(SILVER_DIR / "uniprot.db", log)
    try:
        silver.run(files, version_tag, force=force_silver, reviewed_only=reviewed_only)
    finally:
        silver.close()

    # ------------------------------------------------------------------ #
    # GO                                                                   #
    # ------------------------------------------------------------------ #
    log.info("[GO] ▶ 铜层")
    go_bronze = GOBronze(RAW_DIR, log)
    go_files = go_bronze.run(version_tag)

    log.info("[GO] ▶ 银层")
    go_silver = GOSilver(SILVER_DIR / "go.db", log)
    try:
        go_silver.run(go_files, version_tag, force=force_silver)
    finally:
        go_silver.close()

    # ------------------------------------------------------------------ #
    # KEGG                                                                 #
    # ------------------------------------------------------------------ #
    log.info("[KEGG] ▶ 铜层")
    kegg_bronze = KEGGBronze(RAW_DIR, log)
    kegg_files = kegg_bronze.run(version_tag)

    log.info("[KEGG] ▶ 银层")
    kegg_silver = KEGGSilver(SILVER_DIR / "kegg.db", log)
    try:
        kegg_silver.run(kegg_files, version_tag, force=force_silver)
    finally:
        kegg_silver.close()

    # ------------------------------------------------------------------ #
    # ChEMBL                                                               #
    # ------------------------------------------------------------------ #
    log.info("[ChEMBL] ▶ 铜层")
    chembl_bronze = ChEMBLBronze(RAW_DIR, log)
    chembl_files = chembl_bronze.run(version_tag)

    log.info("[ChEMBL] ▶ 银层")
    chembl_silver = ChEMBLSilver(SILVER_DIR / "chembl.db", log)
    try:
        chembl_silver.run(chembl_files, version_tag, force=force_silver)
    finally:
        chembl_silver.close()

    # ------------------------------------------------------------------ #
    # Open Targets                                                         #
    # ------------------------------------------------------------------ #
    log.info("[OpenTargets] ▶ 铜层")
    ot_bronze = OpenTargetsBronze(RAW_DIR, log)
    ot_files = ot_bronze.run(version_tag)

    log.info("[OpenTargets] ▶ 银层")
    ot_silver = OpenTargetsSilver(SILVER_DIR / "opentargets.db", log)
    try:
        ot_silver.run(ot_files, version_tag, force=force_silver)
    finally:
        ot_silver.close()

    # ------------------------------------------------------------------ #
    # Reactome                                                             #
    # ------------------------------------------------------------------ #
    log.info("[Reactome] ▶ 铜层")
    reactome_bronze = ReactomeBronze(RAW_DIR, log)
    reactome_files = reactome_bronze.run(version_tag)

    log.info("[Reactome] ▶ 银层")
    reactome_silver = ReactomeSilver(SILVER_DIR / "reactome.db", log)
    try:
        reactome_silver.run(reactome_files, version_tag, force=force_silver)
    finally:
        reactome_silver.close()

    # ------------------------------------------------------------------ #
    # ClinVar                                                              #
    # ------------------------------------------------------------------ #
    log.info("[ClinVar] ▶ 铜层")
    clinvar_bronze = ClinVarBronze(RAW_DIR, log)
    clinvar_files = clinvar_bronze.run(version_tag)

    log.info("[ClinVar] ▶ 银层")
    clinvar_silver = ClinVarSilver(SILVER_DIR / "clinvar.db", log)
    try:
        clinvar_silver.run(clinvar_files, version_tag, force=force_silver)
    finally:
        clinvar_silver.close()

    # ------------------------------------------------------------------ #
    # BindingDB                                                            #
    # ------------------------------------------------------------------ #
    log.info("[BindingDB] ▶ 铜层")
    bindingdb_bronze = BindingDBBronze(RAW_DIR, log)
    bindingdb_files = bindingdb_bronze.run(version_tag)

    log.info("[BindingDB] ▶ 银层")
    bindingdb_silver = BindingDBSilver(SILVER_DIR / "bindingdb.db", log)
    try:
        bindingdb_silver.run(bindingdb_files, version_tag, force=force_silver)
    finally:
        bindingdb_silver.close()

    # ------------------------------------------------------------------ #
    # STRING                                                               #
    # ------------------------------------------------------------------ #
    log.info("[STRING] ▶ 铜层")
    string_bronze = StringBronze(RAW_DIR, log)
    string_files = string_bronze.run(version_tag)

    log.info("[STRING] ▶ 银层")
    string_silver = StringSilver(SILVER_DIR / "string.db", log)
    try:
        string_silver.run(string_files, version_tag, force=force_silver)
    finally:
        string_silver.close()

    # ------------------------------------------------------------------ #
    # UniChem                                                              #
    # ------------------------------------------------------------------ #
    log.info("[UniChem] ▶ 铜层")
    unichem_bronze = UniChemBronze(RAW_DIR, log)
    unichem_files = unichem_bronze.run(version_tag)

    log.info("[UniChem] ▶ 银层")
    unichem_silver = UniChemSilver(SILVER_DIR / "unichem.db", log)
    try:
        unichem_silver.run(unichem_files, version_tag, force=force_silver)
    finally:
        unichem_silver.close()

    # ------------------------------------------------------------------ #
    # Disease Ontology (EFO + MONDO + MeSH)                              #
    # ------------------------------------------------------------------ #
    log.info("[Ontology] ▶ 铜层")
    onto_bronze = OntologyBronze(RAW_DIR, log)
    onto_files = onto_bronze.run(version_tag)

    log.info("[Ontology] ▶ 银层")
    onto_silver = OntologySilver(SILVER_DIR / "ontology.db", log)
    try:
        onto_silver.run(onto_files, version_tag, force=force_silver)
    finally:
        onto_silver.close()

    # ------------------------------------------------------------------ #
    # GWAS Catalog                                                        #
    # ------------------------------------------------------------------ #
    log.info("[GWAS] ▶ 铜层")
    gwas_bronze = GWASBronze(RAW_DIR, log)
    gwas_files = gwas_bronze.run(version_tag)

    log.info("[GWAS] ▶ 银层")
    gwas_silver = GWASSilver(SILVER_DIR / "gwas.db", log)
    try:
        gwas_silver.run(gwas_files, version_tag, force=force_silver)
    finally:
        gwas_silver.close()

    # ------------------------------------------------------------------ #
    # DrugCentral                                                         #
    # ------------------------------------------------------------------ #
    log.info("[DrugCentral] ▶ 铜层")
    dc_bronze = DrugCentralBronze(RAW_DIR, log)
    dc_files = dc_bronze.run(version_tag)

    log.info("[DrugCentral] ▶ 银层")
    dc_silver = DrugCentralSilver(SILVER_DIR / "drugcentral.db", log)
    try:
        dc_silver.run(dc_files, version_tag, force=force_silver)
    finally:
        dc_silver.close()

    # ------------------------------------------------------------------ #
    # SIDER                                                               #
    # ------------------------------------------------------------------ #
    log.info("[SIDER] ▶ 铜层")
    sider_bronze = SIDERBronze(RAW_DIR, log)
    sider_files = sider_bronze.run("v4.1")

    log.info("[SIDER] ▶ 银层")
    sider_silver = SIDERSilver(SILVER_DIR / "sider.db", log)
    try:
        sider_silver.run(sider_files, "v4.1", force=force_silver)
    finally:
        sider_silver.close()

    # ------------------------------------------------------------------ #
    # PDB                                                                 #
    # ------------------------------------------------------------------ #
    log.info("[PDB] ▶ 铜层")
    pdb_bronze = PDBBronze(RAW_DIR, log)
    pdb_files = pdb_bronze.run(version_tag)

    log.info("[PDB] ▶ 银层")
    pdb_silver = PDBSilver(SILVER_DIR / "pdb.db", log)
    try:
        pdb_silver.run(pdb_files, version_tag, force=force_silver)
    finally:
        pdb_silver.close()

    # ------------------------------------------------------------------ #
    # DepMap                                                              #
    # ------------------------------------------------------------------ #
    log.info("[DepMap] ▶ 铜层")
    depmap_bronze = DepMapBronze(RAW_DIR, log)
    depmap_files = depmap_bronze.run(version_tag)

    log.info("[DepMap] ▶ 银层")
    depmap_silver = DepMapSilver(SILVER_DIR / "depmap.db", log)
    try:
        depmap_silver.run(depmap_files, version_tag, force=force_silver)
    finally:
        depmap_silver.close()

    # ------------------------------------------------------------------ #
    # ClinicalTrials                                                      #
    # ------------------------------------------------------------------ #
    log.info("[ClinicalTrials] ▶ 铜层")
    ct_bronze = ClinicalTrialsBronze(RAW_DIR, log)
    ct_files = ct_bronze.run(version_tag)

    log.info("[ClinicalTrials] ▶ 银层")
    ct_silver = ClinicalTrialsSilver(SILVER_DIR / "clinicaltrials.db", log)
    try:
        ct_silver.run(ct_files, version_tag, force=force_silver)
    finally:
        ct_silver.close()

    # ------------------------------------------------------------------ #
    # PubChem                                                             #
    # ------------------------------------------------------------------ #
    log.info("[PubChem] ▶ 铜层")
    pubchem_bronze = PubChemBronze(RAW_DIR, log)
    pubchem_files = pubchem_bronze.run(version_tag)

    log.info("[PubChem] ▶ 银层")
    pubchem_silver = PubChemSilver(
        SILVER_DIR / "pubchem.db", log,
        unichem_db=SILVER_DIR / "unichem.db",
    )
    try:
        pubchem_silver.run(pubchem_files, version_tag, force=force_silver)
    finally:
        pubchem_silver.close()

    # ------------------------------------------------------------------ #
    # TherapeuticAbDb / Thera-SAbDab                                     #
    # ------------------------------------------------------------------ #
    log.info("[TheraSAbDab] ▶ 铜层")
    thera_bronze = TheraSAbDabBronze(RAW_DIR, log)
    thera_files = thera_bronze.run(version_tag)

    log.info("[TheraSAbDab] ▶ 银层")
    thera_silver = TheraSAbDabSilver(SILVER_DIR / "therasabdab.db", log)
    try:
        thera_silver.run(thera_files, version_tag, force=force_silver)
    finally:
        thera_silver.close()

    # ------------------------------------------------------------------ #
    # IMGT                                                                #
    # ------------------------------------------------------------------ #
    log.info("[IMGT] ▶ 铜层")
    imgt_bronze = IMGTBronze(RAW_DIR, log)
    imgt_files  = imgt_bronze.run(version_tag)

    log.info(f"[IMGT] ▶ 银层（{len(imgt_files)} 个文件）")
    imgt_silver = IMGTSilver(SILVER_DIR / "imgt.db", log)
    try:
        imgt_silver.run(imgt_files, version_tag, force=force_silver)
    finally:
        imgt_silver.close()

    # ------------------------------------------------------------------ #
    # SAbDab                                                              #
    # ------------------------------------------------------------------ #
    log.info("[SAbDab] ▶ 铜层")
    sabdab_bronze = SAbDabBronze(RAW_DIR, log)
    sabdab_files  = sabdab_bronze.run(version_tag)

    log.info("[SAbDab] ▶ 银层")
    sabdab_silver = SAbDabSilver(SILVER_DIR / "sabdab.db", log)
    try:
        sabdab_silver.run(sabdab_files, version_tag, force=force_silver)
    finally:
        sabdab_silver.close()

    # ------------------------------------------------------------------ #
    # PROTAC-DB 3.0                                                       #
    # ------------------------------------------------------------------ #
    log.info("[PROTAC-DB] ▶ 铜层")
    protac_bronze = PRORACDBBronze(RAW_DIR, log)
    protac_files  = protac_bronze.run(version_tag, force=False)

    log.info("[PROTAC-DB] ▶ 银层")
    protac_silver = PRORACDBSilver(SILVER_DIR / "protacdb.db", log)
    try:
        protac_silver.run(protac_files, version_tag, force=force_silver)
    finally:
        protac_silver.close()

    # ------------------------------------------------------------------ #
    # TPDdb                                                               #
    # ------------------------------------------------------------------ #
    log.info("[TPDdb] ▶ 铜层")
    tpddb_bronze = TPDdbBronze(raw_dir=RAW_DIR, logger=log)
    tpddb_bronze.run(version_tag=version_tag, force=False)

    log.info("[TPDdb] ▶ 银层")
    tpddb_folder = RAW_DIR / "tpddb" / version_tag
    tpddb_silver = TPDdbSilver(db_path=SILVER_DIR / "tpddb.db", logger=log)
    try:
        tpddb_silver.run(folder=tpddb_folder, version_tag=version_tag, force=force_silver)
    finally:
        tpddb_silver.close()

    # ------------------------------------------------------------------ #
    # CovBinderInPDB（2022Q4 版本固定）                                   #
    # ------------------------------------------------------------------ #
    log.info("[CovBinderInPDB] ▶ 铜层")
    cov_bronze = CovBinderInPDBBronze(raw_dir=RAW_DIR, logger=log)
    cov_bronze.run(version_tag="2022Q4", force=False)

    log.info("[CovBinderInPDB] ▶ 银层")
    cov_folder = RAW_DIR / "covbinderinpdb" / "2022Q4"
    cov_silver = CovBinderInPDBSilver(db_path=SILVER_DIR / "covbinderinpdb.db", logger=log)
    try:
        cov_silver.run(folder=cov_folder, version_tag="2022Q4", force=force_silver)
    finally:
        cov_silver.close()

    # ------------------------------------------------------------------ #
    # CAMP / CAMPR4                                                       #
    # ------------------------------------------------------------------ #
    log.info("[CAMP] ▶ 铜层")
    camp_bronze = CAMPBronze(raw_dir=RAW_DIR, logger=log)
    camp_bronze.run(version_tag="2026Q1", force=False)

    log.info("[CAMP] ▶ 银层")
    camp_folder = RAW_DIR / "camp" / "2026Q1"
    camp_silver = CAMPSilver(db_path=SILVER_DIR / "camp.db", logger=log)
    try:
        camp_silver.run(folder=camp_folder, version_tag="2026Q1", force=force_silver)
    finally:
        camp_silver.close()

    # ------------------------------------------------------------------ #
    # DRAMP 3.0                                                           #
    # ------------------------------------------------------------------ #
    log.info("[DRAMP] ▶ 铜层")
    dramp_bronze = DRAMPBronze(raw_dir=RAW_DIR, logger=log)
    dramp_bronze.run(version_tag="2026Q1", force=False)

    log.info("[DRAMP] ▶ 银层")
    dramp_folder = RAW_DIR / "dramp" / "2026Q1"
    dramp_silver = DRAMPSilver(db_path=SILVER_DIR / "dramp.db", logger=log)
    try:
        dramp_silver.run(folder=dramp_folder, version_tag="2026Q1", force=force_silver)
    finally:
        dramp_silver.close()

    # ------------------------------------------------------------------ #
    # ADCdb                                                               #
    # ------------------------------------------------------------------ #
    log.info("[ADCdb] ▶ 铜层")
    adcdb_bronze = ADCdbBronze(RAW_DIR, log)
    adcdb_files  = adcdb_bronze.run(version_tag, force=False)

    log.info("[ADCdb] ▶ 银层")
    adcdb_silver = ADCdbSilver(SILVER_DIR / "adcdb.db", log)
    try:
        adcdb_silver.run(adcdb_files, version_tag, force=force_silver)
    finally:
        adcdb_silver.close()

    # ------------------------------------------------------------------ #
    # 后续数据源在此追加，结构相同：bronze.run() → silver.run()            #
    # ------------------------------------------------------------------ #

    log.info(f"全部完成，总耗时 {time.time() - t0:.1f}s")


def main():
    parser = argparse.ArgumentParser(description="BioMed Lakehouse 数据流水线")
    parser.add_argument(
        "--version", default="2026_03",
        help="版本标签，对应 data/raw/<source>/<version>/ 目录（默认：2026_03）",
    )
    parser.add_argument(
        "--force-silver", action="store_true",
        help="强制重建银层，忽略已有数据（修改了表结构或解析逻辑后使用）",
    )
    parser.add_argument(
        "--all-proteins", action="store_true",
        help="银层入库全部蛋白（SwissProt + TrEMBL），默认只入库 reviewed SwissProt",
    )
    args = parser.parse_args()
    run(args.version, args.force_silver, not args.all_proteins)


if __name__ == "__main__":
    main()
