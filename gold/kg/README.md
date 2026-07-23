# PharmaBrain 知识图谱（KG）使用说明

> **最后更新**：2026-03-25
> **图谱版本**：V2（17种节点 / 32种边）
> **数据规模**：节点 ~459万 / 边 ~2232万 / CSV ~2.3GB

---

## 目录

1. [目录结构](#目录结构)
2. [前置要求](#前置要求)
3. [快速开始](#快速开始)
4. [详细工作流](#详细工作流)
5. [节点与边总览](#节点与边总览)
6. [导入后操作](#导入后操作)
7. [常用 Cypher 查询](#常用-cypher-查询)
8. [重建与更新](#重建与更新)
9. [已知限制](#已知限制)
10. [故障排查](#故障排查)

---

## 目录结构

```
gold/kg/
├── README.md                  ← 本文件
├── run_export.py              ← 步骤1：银层 SQLite → CSV
├── run_import.py              ← 步骤2：CSV → Neo4j
├── exporters/
│   ├── base.py                ← 基础类（节点/边导出器通用逻辑）
│   ├── nodes/                 ← 17个节点导出器
│   │   ├── protein.py         ← Protein（UniProt + STRING + DRAMP）
│   │   ├── gene.py            ← Gene（UniProt Ensembl xrefs）
│   │   ├── compound.py        ← Compound（ChEMBL）
│   │   ├── disease.py         ← Disease（EFO + MONDO + MeSH）
│   │   ├── go_term.py         ← GOTerm（GO obo）
│   │   ├── pathway.py         ← Pathway（KEGG + Reactome）
│   │   ├── subcellular_location.py
│   │   ├── ec_number.py
│   │   ├── variant.py         ← Variant（ClinVar + GWAS）
│   │   ├── side_effect.py     ← SideEffect（SIDER）
│   │   ├── pdb_entry.py       ← PDBEntry（PDB/SIFTS）
│   │   ├── clinical_trial.py  ← ClinicalTrial（ClinicalTrials.gov）
│   │   ├── cell_line.py       ← CellLine（DepMap）
│   │   ├── antibody.py        ← Antibody（TheraSAbDab + SAbDab）
│   │   ├── adc.py             ← ADC（ADCdb）
│   │   ├── amp.py             ← AMP（DRAMP）
│   │   └── germline_gene.py   ← GermlineGene（IMGT）
│   └── edges/                 ← 32个边导出器
│       └── *.py
└── csv/
    ├── nodes/                 ← 17个节点 CSV（~622 MB）
    └── edges/                 ← 32个边 CSV（~1.7 GB）
```

---

## 前置要求

### Python 环境

```bash
# 在项目根目录运行（奖章架构尝试/）
pip install sqlite3  # 通常已内置
```

### Neo4j

推荐 **Neo4j 5.x Community Edition**，通过 Docker 安装：

```bash
docker pull neo4j:5.18-community
```

### 磁盘空间

| 阶段                | 占用            |
|---------------------|-----------------|
| 银层 SQLite（28个DB） | ~50 GB          |
| 金层 CSV            | ~2.3 GB         |
| Neo4j 数据库        | ~15-25 GB（估计） |

---

## 快速开始

```bash
# 在项目根目录（奖章架构尝试/）执行以下步骤

# 步骤1：生成 CSV（约 20 分钟）
python -m gold.kg.run_export

# 步骤2：批量导入（用临时容器跑 neo4j-admin，约 10-30 分钟）
# --csv-root /csv 对应容器内挂载路径
python -m gold.kg.run_import --run --csv-root /csv

# 步骤3：启动 Neo4j 正式服务
docker run -d \
  --name pharmabrain-kg \
  -p 7474:7474 -p 7687:7687 \
  -v $(pwd)/data/neo4j:/data \
  -e NEO4J_AUTH=neo4j/pharma2026 \
  -e NEO4J_PLUGINS='["apoc"]' \
  -e NEO4J_dbms_memory_heap_initial__size=4g \
  -e NEO4J_dbms_memory_heap_max__size=8g \
  neo4j:5.18-community
# 如果名字冲突，删除名字
docker rm pharmabrain-kg

# 停止neo4j
docker stop pharmabrain-kg

# 步骤4：建索引（复制输出的 Cypher 到 Neo4j Browser 执行）
python -m gold.kg.run_import --post-index

# 检查neo4j是否初始化完成
docker logs pharmabrain-kg | tail -5

```


浏览器访问：http://localhost:7474
默认账号：`neo4j` / `pharma2026`

---

## 详细工作流

### 步骤1：生成 CSV

```bash
# 全量导出（已存在的文件跳过）
python -m gold.kg.run_export

# 强制重建所有 CSV
python -m gold.kg.run_export --force

# 只重建节点
python -m gold.kg.run_export --only nodes --force

# 只重建边
python -m gold.kg.run_export --only edges --force

# 只重建指定节点/边（按标签名匹配，大小写不敏感）
python -m gold.kg.run_export --target Protein --force
python -m gold.kg.run_export --target TARGETS --force
```

导出日志示例：
```
10:12:05 [INFO] gold.nodes.Protein: ✓ Protein 节点导出完成：20,416 行 → proteins.csv
10:12:07 [INFO] gold.nodes.Compound: ✓ Compound 节点导出完成：2,409,270 行 → compounds.csv
...
10:20:11 [INFO] gold.kg: ═══ 完成，共导出 4,590,734 行，耗时 92.1s ═══
```

### 步骤2：部署 Neo4j

```bash
# 推荐配置（16GB+ 内存机器）
docker run -d \
  --name pharmabrain-kg \
  -p 7474:7474 -p 7687:7687 \
  -v $(pwd)/data/neo4j:/data \
  -v $(pwd)/gold/kg/csv:/import \      # 挂载 CSV 目录（import full 需要）
  -e NEO4J_AUTH=neo4j/pharma2026 \
  -e NEO4J_PLUGINS='["apoc"]' \
  -e NEO4J_dbms_memory_heap_initial__size=4g \
  -e NEO4J_dbms_memory_heap_max__size=12g \
  -e NEO4J_dbms_memory_pagecache_size=4g \
  neo4j:5.18-community
```

### 步骤3：批量导入

```bash
# 查看将执行的命令（不实际执行）
python -m gold.kg.run_import

# 在 Docker 容器内执行（推荐）
python -m gold.kg.run_import --run --docker pharmabrain-kg

# 在本机执行（需要 neo4j-admin 在 PATH 中）
python -m gold.kg.run_import --run

# 指定自定义数据库名
python -m gold.kg.run_import --run --db pharmabrain --docker pharmabrain-kg

# 指定 neo4j-admin 路径
python -m gold.kg.run_import --run --neo4j-admin /var/lib/neo4j/bin/neo4j-admin
```

> **注意**：`neo4j-admin database import full` 要求数据库处于**停止状态**。
> 导入完成后，使用 `--overwrite-destination=true`（默认开启）会覆盖已有数据库。

### 步骤4：建索引

导入完成、Neo4j 启动后，在 Neo4j Browser（http://localhost:7474）中执行：

```bash
# 打印所有索引/约束 Cypher
python -m gold.kg.run_import --post-index
```

将输出的 Cypher 粘贴到 Neo4j Browser 执行，建立唯一性约束和查询索引（约 2-5 分钟）。

---

## 节点与边总览

### 节点（17种）

| #  | 标签                  | 主键                 | 数量      | 主来源             |
|----|-----------------------|----------------------|-----------|--------------------|
| 1  | `Protein`             | `uniprot_id`         | 20,416    | UniProt            |
| 2  | `Gene`                | `ensembl_gene_id`    | 52,332    | UniProt xrefs      |
| 3  | `Compound`            | `standard_inchi_key` | 2,409,270 | ChEMBL             |
| 4  | `Disease`             | `term_id`            | 150,544   | EFO+MONDO+MeSH     |
| 5  | `GOTerm`              | `go_id`              | 38,739    | GO                 |
| 6  | `Pathway`             | `pathway_id`         | 2,437     | KEGG+Reactome      |
| 7  | `SubcellularLocation` | `location_name`      | 245       | UniProt            |
| 8  | `ECNumber`            | `ec_number`          | 1,370     | UniProt            |
| 9  | `Variant`             | `variant_id`         | 1,206,082 | ClinVar+GWAS       |
| 10 | `SideEffect`          | `meddra_cui`         | 4,251     | SIDER              |
| 11 | `PDBEntry`            | `pdb_id`             | 250,359   | PDB/SIFTS          |
| 12 | `ClinicalTrial`       | `nct_id`             | 439,658   | ClinicalTrials.gov |
| 13 | `CellLine`            | `depmap_id`          | 1,826     | DepMap             |
| 14 | `Antibody`            | `antibody_id`        | 11,699    | TheraSAbDab+SAbDab |
| 15 | `ADC`                 | `adc_id`             | 115       | ADCdb              |
| 16 | `AMP`                 | `dramp_id`           | 590       | DRAMP              |
| 17 | `GermlineGene`        | `allele`             | 801       | IMGT               |

**多标签节点**：
- `:Protein:AMP` — 有 UniProt 收录的抗菌肽（~284个）
- `:Compound:Degrader` — PROTAC/MolecularGlue 降解剂（待实现）

### 边（32种）

| 边类型               | 起点          | 终点                | 数量      | 主来源                    |
|----------------------|---------------|---------------------|-----------|---------------------------|
| `ANNOTATED_WITH`     | Protein       | GOTerm              | 275,797   | UniProt-GO                |
| `PARTICIPATES_IN`    | Protein       | Pathway             | 100,857   | KEGG+Reactome             |
| `LOCATED_IN`         | Protein       | SubcellularLocation | 32,993    | UniProt                   |
| `HAS_EC`             | Protein       | ECNumber            | 4,687     | UniProt                   |
| `HAS_STRUCTURE`      | Protein       | PDBEntry            | 1,933,954 | SIFTS                     |
| `INTERACTS_WITH`     | Protein       | Protein             | 1,823,860 | STRING(≥400)              |
| `ENCODES`            | Gene          | Protein             | 50,864    | UniProt                   |
| `TARGETS`            | Compound      | Protein             | 8,148,860 | ChEMBL+BindingDB+DrugBank |
| `COVALENTLY_TARGETS` | Compound      | Protein             | 0 ⚠️      | CovBinderInPDB            |
| `DEGRADES`           | Compound      | Protein             | 9,027     | PROTAC-DB                 |
| `METABOLIZED_BY`     | Compound      | Protein             | 5,618     | DrugBank                  |
| `TRANSPORTED_BY`     | Compound      | Protein             | 3,348     | DrugBank                  |
| `HAS_INDICATION`     | Compound      | Disease             | 93,692    | ChEMBL+DrugBank           |
| `HAS_SIDE_EFFECT`    | Compound      | SideEffect          | 64,531    | SIDER                     |
| `TESTED_IN`          | Compound      | ClinicalTrial       | 109,253   | ChEMBL-NCT                |
| `INTERACTS_WITH`     | Compound      | Compound            | 2,188,908 | DrugBank-DDI              |
| `IS_A`               | Disease       | Disease             | 298,451   | Ontology                  |
| `IS_A`               | GOTerm        | GOTerm              | 73,004    | GO                        |
| `IS_A`               | Pathway       | Pathway             | 2,864     | Reactome                  |
| `ASSOCIATED_WITH`    | Variant       | Disease             | 859,280   | GWAS                      |
| `CAUSES`             | Variant       | Disease             | 331,293   | ClinVar                   |
| `ASSOCIATED_WITH`    | Gene          | Disease             | 700,877   | OpenTargets               |
| `HAS_DEPENDENCY`     | CellLine      | Gene                | 2,014,326 | DepMap                    |
| `TARGETS`            | Antibody      | Protein             | 142       | TheraSAbDab               |
| `USES_GERMLINE`      | Antibody      | GermlineGene        | 29,470    | SAbDab→IMGT               |
| `HAS_STRUCTURE`      | Antibody      | PDBEntry            | 10,566    | SAbDab                    |
| `ENCODED_BY`         | AMP           | Protein             | 284       | DRAMP                     |
| `STUDIES`            | ClinicalTrial | Disease             | 3,158,002 | ClinicalTrials            |

---

## 导入后操作

### 验证图谱规模

```cypher
// 各节点数量
MATCH (n) RETURN labels(n)[0] AS label, count(n) AS count
ORDER BY count DESC;

// 各边类型数量
MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS count
ORDER BY count DESC;

// 总节点数
MATCH (n) RETURN count(n);

// 总边数
MATCH ()-[r]->() RETURN count(r);
```

### 索引状态

```cypher
SHOW INDEXES;
SHOW CONSTRAINTS;
```

---

## 常用 Cypher 查询

### 靶点药物查询

```cypher
// EGFR 的所有 IC50 < 10nM 抑制剂
MATCH (c:Compound)-[r:TARGETS]->(p:Protein {gene_name: 'EGFR'})
WHERE r.activity_type = 'IC50' AND r.activity_value < 10
RETURN c.pref_name, c.chembl_id, r.activity_value
ORDER BY r.activity_value ASC
LIMIT 20;
```

### 通路分析

```cypher
// TP53 参与的所有通路
MATCH (p:Protein {gene_name: 'TP53'})-[:PARTICIPATES_IN]->(pw:Pathway)
RETURN pw.name, pw.source
ORDER BY pw.source, pw.name;
```

### 蛋白质互作网络

```cypher
// BRCA1 的直接相互作用蛋白（STRING 高置信度）
MATCH (p:Protein {gene_name: 'BRCA1'})-[r:INTERACTS_WITH]-(q:Protein)
WHERE r.combined_score >= 700
RETURN q.gene_name, q.protein_name, r.combined_score
ORDER BY r.combined_score DESC
LIMIT 20;
```

### 疾病关联

```cypher
// 乳腺癌相关的高置信度基因（OpenTargets）
MATCH (g:Gene)-[r:ASSOCIATED_WITH]->(d:Disease)
WHERE d.name CONTAINS 'breast carcinoma' AND r.overall_score >= 0.5
RETURN g.hgnc_symbol, r.overall_score, r.genetic_score
ORDER BY r.overall_score DESC
LIMIT 20;
```

### 药物副作用

```cypher
// 阿司匹林的副作用
MATCH (c:Compound)-[:HAS_SIDE_EFFECT]->(s:SideEffect)
WHERE c.pref_name =~ '(?i).*aspirin.*'
RETURN c.pref_name, s.meddra_term;
```

### 共价抑制剂（PROTAC降解剂）

```cypher
// 靶向 BRD4 的 PROTAC 降解剂
MATCH (c:Compound)-[r:DEGRADES]->(p:Protein {gene_name: 'BRD4'})
RETURN c.chembl_id, c.pref_name, r.dc50_nm, r.e3_ligase
ORDER BY r.dc50_nm ASC
LIMIT 10;
```

### 多跳路径

```cypher
// 化合物 → 靶点 → 通路（两跳）
MATCH (c:Compound {pref_name: 'Imatinib'})-[:TARGETS]->(p:Protein)-[:PARTICIPATES_IN]->(pw:Pathway)
RETURN c.pref_name, p.gene_name, pw.name, pw.source
LIMIT 30;
```

### ADC 查询

```cypher
// 已批准的 ADC 及靶点
MATCH (a:ADC)-[:TARGETS]->(p:Protein)
WHERE a.drug_status = 'Approved'
RETURN a.name, a.dar, p.gene_name;
```

---

## 重建与更新

### 重建单个节点类型

```bash
# 例：更新 Compound 节点（ChEMBL 新版本后）
python -m gold.kg.run_export --target Compound --force
# 重新导入（覆盖整个数据库）
python -m gold.kg.run_import --run --docker pharmabrain-kg
```

### 只更新边（节点不变）

```bash
python -m gold.kg.run_export --only edges --force
python -m gold.kg.run_import --run --docker pharmabrain-kg
```

### 添加新数据源

1. 在 `exporters/nodes/` 或 `exporters/edges/` 下创建新导出器
2. 在 `run_export.py` 的 `NODE_EXPORTERS` 或 `EDGE_EXPORTERS` 中注册
3. 如果是新边类型，在 `run_import.py` 的 `EDGE_FILES` 中添加
4. 重新运行 export + import

---

## 已知限制

| 问题                         | 影响                                                                         | 状态       |
|------------------------------|------------------------------------------------------------------------------|------------|
| `COVALENTLY_TARGETS` 边为空  | CovBinderInPDB cov_binders.inchikey 全 NULL，需 RDKit 从 SMILES 计算 InChIKey | 待修复     |
| `Antibody:TARGETS` 覆盖率低  | TheraSAbDab uniprot_id 89% NULL（142条有效）                                   | 数据源问题 |
| `HAS_DEPENDENCY` Gene 接驳率 | DepMap gene_symbol → Ensembl 匹配率受命名差异影响                            | 部分覆盖   |
| TPDdb `DEGRADES` 未入库      | tpd_compounds 无 InChIKey 字段                                               | 待修复     |
| DrugBank ADC 降解剂文本降级  | ADCdb FK 全 NULL，组件信息只有文本字段                                        | 数据源问题 |

---

## 故障排查

### import full 报错：数据库已存在

```bash
# 默认已开启 --overwrite-destination=true，若仍报错：
docker exec pharmabrain-kg neo4j-admin database drop neo4j
python -m gold.kg.run_import --run --docker pharmabrain-kg
```

### import full 报错：CSV 格式错误

```bash
# 检查问题文件头部
head -2 gold/kg/csv/nodes/compounds.csv
# 检查是否有特殊字符
python3 -c "
import csv
with open('gold/kg/csv/nodes/compounds.csv') as f:
    reader = csv.reader(f)
    for i, row in enumerate(reader):
        if i > 5: break
        print(i, len(row), row[:3])
"
```

### Neo4j 内存不足

调整 Docker 启动参数（需要重建容器）：
```bash
-e NEO4J_dbms_memory_heap_max__size=16g
-e NEO4J_dbms_memory_pagecache_size=8g
```

### 节点 ID 冲突

不同节点类型使用独立的 ID 空间（`:ID(Protein)`、`:ID(Compound)` 等），不会跨类型冲突。
若同类型内出现重复 ID，检查对应导出器的去重逻辑。

### 重新导出后边失效

边依赖节点的 `:ID` 值，只要 ID 字段（主键）不变，边不受影响。
若主键逻辑有改动，需同时重建相关节点和边。


