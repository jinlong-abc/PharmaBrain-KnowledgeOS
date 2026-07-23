# KG 三版本方案设计

> **设计原则**：同一份银层数据，三个版本在"节点颗粒度"上取不同权衡。
> 颗粒度越粗 → 查询路径短/图小/构建快，但灵活性低；
> 颗粒度越细 → 查询更精准/可扩展，但边规模爆炸/构建成本高。
>
> **配套文件**：[KG全局节点类型设计.md](KG全局节点类型设计.md) · [KG全局边设计.md](KG全局边设计.md)
> **最后更新**：2026-03-25

---

## 一、三版本总览对比

| 维度 | V1 精简版 | V2 全量版 | V3 均衡版（推荐）|
|------|-----------|-----------|-----------------|
| **定位** | 药物-靶点核心，快速落地 | 完整生物知识图谱 | 覆盖主要场景，可扩展 |
| **节点类型数** | **6** | **17** | **11** |
| **边类型数** | **8** | **34** | **20** |
| **估计节点数** | ~250万 | ~310万 | ~270万 |
| **估计边数** | ~1,200万 | ~3,500万+ | ~2,000万 |
| **构建复杂度** | 低 | 高 | 中 |
| **典型查询** | "EGFR 的抑制剂有哪些" | "靶向 HER2 的 ADC 使用了哪种胚系基因" | "TP53 突变与哪些癌症相关，有哪些临床试验" |

---

## 二、节点类型分配

### 2.1 节点归宿一览

| 节点类型 | V1 精简版 | V2 全量版 | V3 均衡版 |
|----------|-----------|-----------|-----------|
| `Protein` | ✅ 独立节点 | ✅ 独立节点 | ✅ 独立节点 |
| `Compound` | ✅ 独立节点 | ✅ 独立节点 | ✅ 独立节点 |
| `Disease` | ✅ 独立节点 | ✅ 独立节点 | ✅ 独立节点 |
| `Gene` | ⚠️ Protein 属性 `gene_name` | ✅ 独立节点 | ✅ 独立节点 |
| `GOTerm` | ⚠️ Protein 属性列表 `go_terms[]` | ✅ 独立节点 | ✅ 独立节点（保留层级边）|
| `Pathway` | ⚠️ Protein 属性列表 `pathways[]` | ✅ 独立节点 | ✅ 独立节点 |
| `Variant` | ⚠️ Gene/Protein 属性 | ✅ 独立节点 | ✅ 独立节点 |
| `ClinicalTrial` | ⚠️ Compound 属性 `max_phase` | ✅ 独立节点 | ✅ 独立节点 |
| `SideEffect` | ⚠️ Compound 属性列表 `side_effects[]` | ✅ 独立节点 | ⚠️ Compound 属性列表 |
| `Antibody` | ⚠️ Compound `:Antibody` 标签 | ✅ 独立节点 | ✅ 独立节点 |
| `ADC` | ⚠️ Compound `:ADC` 标签 | ✅ 独立节点 | ✅ 独立节点 |
| `PDBEntry` | ❌ 不建 | ✅ 独立节点 | ⚠️ 轻量节点（仅 pdb_id + resolution）|
| `SubcellularLocation` | ⚠️ Protein 属性 | ✅ 独立节点 | ⚠️ Protein 标签（`:Nucleus` 等）|
| `ECNumber` | ⚠️ Protein 属性 | ✅ 独立节点 | ⚠️ Protein 属性 |
| `CellLine` | ❌ 不建 | ✅ 独立节点 | ❌ 不建（DepMap 作为独立子图）|
| `AMP` | ⚠️ Protein `:AMP` 标签 | ✅ 独立节点 | ⚠️ Protein `:AMP` 标签 |
| `GermlineGene` | ❌ 不建 | ✅ 独立节点 | ❌ 不建 |

---

## 三、各版本详细设计

---

### V1 精简版 — 药物-靶点核心图

**定位**：最快落地，聚焦药物发现的最核心查询路径。适合 MVP 阶段或计算资源受限场景。

#### 节点（6 类）

| # | 节点 | 主键 | 关键属性 | 特殊处理 |
|---|------|------|---------|---------|
| 1 | `Protein` | `uniprot_id` | gene_name, protein_name, organism, go_terms[], pathways[], subcellular_locations[], ec_numbers[] | GO/Pathway/SubcellularLocation/ECNumber 全部降为 JSON 数组属性 |
| 2 | `Compound` | `standard_inchi_key` | chembl_id, drugbank_id, pref_name, max_phase, smiles, mw, drug_description, mechanism_of_action, side_effects[], drug_groups[] | SideEffect 降为属性列表；Antibody/ADC/Degrader 用标签区分（`:Antibody` `:ADC` `:Degrader`）|
| 3 | `Disease` | `term_id` | name, ontology_source, definition | EFO/MONDO/MeSH 合并；层级关系 `IS_A` 保留 |
| 4 | `Variant` | `rsid` / `variation_id` | gene_symbol, clinical_significance, chromosome, position, condition_names[] | 直接与 Disease 边连接（跳过 Gene 节点）|
| 5 | `CellLine` | — | — | ❌ 不建，DepMap 依赖性数据暂不纳入 |
| 6 | — | — | — | — |

> 实际只有 4 类独立节点。`CellLine` / `GermlineGene` / `PDBEntry` 全部跳过。

#### 边（8 类）

| # | 边类型 | 主体 | 客体 | 来源 | 规模 |
|---|--------|------|------|------|------|
| 1 | `TARGETS` | Compound | Protein | ChEMBL + BindingDB + DrugBank | ~1,000万 |
| 2 | `HAS_INDICATION` | Compound | Disease | ChEMBL + DrugCentral + DrugBank | ~10万 |
| 3 | `HAS_SIDE_EFFECT` | Compound | Disease | SIDER（合并 SideEffect → Disease 节点）| ~5,000 |
| 4 | `INTERACTS_WITH` | Protein | Protein | STRING（score≥700）| ~100万 |
| 5 | `IS_A` | Disease | Disease | Ontology 层级 | ~数十万 |
| 6 | `CAUSES` | Variant | Disease | ClinVar | ~20-30万 |
| 7 | `ASSOCIATED_WITH` | Variant | Disease | GWAS | ~5万 |
| 8 | `METABOLIZED_BY` | Compound | Protein | DrugBank | ~9,000 |

> **V1 的关键妥协**：
> - GO 注释以属性列表存储，无法做 `(Protein)-[:ANNOTATED_WITH]->(GOTerm)-[:IS_A*]->(GOTerm)` 这类本体层级遍历
> - Pathway 同理，无法做"某通路上下游所有基因"的图查询
> - SideEffect 合并进 Disease 节点（MedDRA → EFO/MeSH 映射），查询副作用等同于查疾病
> - 无 PDBEntry，无法做结构-配体共晶查询

---

### V2 全量版 — 完整生物知识图谱

**定位**：保留所有银层节点类型，最大化覆盖和可扩展性。适合长期维护、支持复杂科研查询。

#### 节点（17 类，全部保留）

与 [KG全局节点类型设计.md](KG全局节点类型设计.md) 完全一致，不重复描述。

关键数量：
```
Protein         ~45,000（人 + 鼠 + 大鼠 + 病原体）
Gene            ~20,000
Compound        ~2,400,000
Disease         ~60,000
GOTerm          48,251
Pathway         3,218（KEGG 370 + Reactome 2,848）
Variant         ~250,000（pathogenic ClinVar + GWAS 显著）
SideEffect      ~5,110
PDBEntry        ~234,000
ClinicalTrial   ~440,000
CellLine        1,774
Antibody        ~16,000
ADC             ~300
AMP             590
SubcellularLocation  ~70
ECNumber        ~4,370
GermlineGene    801
```

#### 边（34 类，全部保留）

与 [KG全局边设计.md](KG全局边设计.md) 完全一致。

> **V2 的主要挑战**：
> - `INTERACTS_WITH`（PPI，STRING 全量）边数达 ~1,400万
> - `TARGETS`（ChEMBL 全量）~1,040万
> - `ANNOTATED_WITH`（GO 全量）~270万
> - `HAS_DEPENDENCY`（DepMap）过滤后仍 ~数百万
> - 总边数预计 **3,000-4,000万**，对 Neo4j 单机是重负
> - `GermlineGene`（801节点）和 `SubcellularLocation`（70节点）边数虽少，增加了维护复杂度

---

### V3 均衡版 — 推荐方案

**定位**：覆盖主要查询场景（药物/靶点/疾病/结构/临床），裁剪掉低查询频率的独立节点，保持图规模可控。

#### 节点（11 类）

| # | 节点 | 主键 | 对比全量版的变化 |
|---|------|------|----------------|
| 1 | `Protein` | `uniprot_id` | 新增标签 `:AMP`（替代 AMP 独立节点）；SubcellularLocation 降为 Neo4j 标签（`:Nucleus` 等），不建独立节点；ECNumber 降为属性 |
| 2 | `Gene` | `ensembl_gene_id` | 保留（ClinVar/GWAS/DepMap 接驳需要）|
| 3 | `Compound` | `standard_inchi_key` | 保留标签体系（`:Antibody` `:ADC` `:Degrader`）；SideEffect 降为属性列表 `side_effects[]` |
| 4 | `Disease` | `term_id` | 同全量版 |
| 5 | `GOTerm` | `go_id` | 保留（本体层级遍历价值高，不可降级）|
| 6 | `Pathway` | `pathway_id` | 保留（通路分析是核心场景）|
| 7 | `Variant` | `rsid` / `variation_id` | 保留（遗传-疾病关联核心节点）|
| 8 | `ClinicalTrial` | `nct_id` | 保留（临床进展查询高频）|
| 9 | `Antibody` | `antibody_id` | 保留（抗体是独立模态，与 Compound 不同结构体系）|
| 10 | `ADC` | `adc_id` | 保留（ADC 是复合体，不能并入 Antibody 或 Compound）|
| 11 | `PDBEntry` | `pdb_id` | 轻量保留：只存 `pdb_id` / `resolution_a` / `method`，去掉 `has_covalent_ligand` 等衍生字段 |

**不建独立节点，改为属性/标签**：

| 原节点 | V3 处理方式 | 查询影响 |
|--------|------------|---------|
| `SubcellularLocation` | Protein 节点标签（`:Nucleus` `:Membrane` 等）| 仍可 `MATCH (p:Protein:Nucleus)` 过滤；无法遍历"定位 → 所有蛋白"的反向路径 |
| `ECNumber` | Protein 属性 `ec_number` (TEXT) | 可属性过滤（`WHERE p.ec_number STARTS WITH '1.1'`）；无层级遍历 |
| `SideEffect` | Compound 属性列表 `side_effects[]` (TEXT[]) | 可属性包含查询；无法做"哪些药有相同副作用"的图遍历 |
| `CellLine` | ❌ 不建 | DepMap 依赖性数据暂不纳入主图；可作为独立子图按需查询 |
| `AMP` | Protein `:AMP` 标签 | 可 `MATCH (p:Protein:AMP)` 过滤；与普通蛋白同表 |
| `GermlineGene` | ❌ 不建 | Antibody 节点保留 `heavy_v_gene`/`light_v_gene` 属性；无等位基因级遍历 |

#### 边（20 类）

| # | 边类型 | 主体 | 客体 | 规模 | 优先级 |
|---|--------|------|------|------|--------|
| 1 | `INTERACTS_WITH` | Protein | Protein | ~300万（STRING score≥500）| P0 |
| 2 | `ANNOTATED_WITH` | Protein | GOTerm | ~270万 | P0 |
| 3 | `PARTICIPATES_IN` | Protein | Pathway | ~100万 | P0 |
| 4 | `TARGETS` | Compound | Protein | ~1,000万 | P0 |
| 5 | `HAS_INDICATION` | Compound | Disease | ~10万 | P0 |
| 6 | `IS_A` | Disease | Disease | ~数十万 | P0 |
| 7 | `IS_A` | GOTerm | GOTerm | ~数十万 | P0 |
| 8 | `ENCODES` | Gene | Protein | ~2万 | P1 |
| 9 | `HAS_VARIANT` | Gene | Variant | ~25万 | P1 |
| 10 | `CAUSES` | Variant | Disease | ~20-30万 | P1 |
| 11 | `ASSOCIATED_WITH` | Variant | Disease | ~5万 | P1 |
| 12 | `ASSOCIATED_WITH` | Gene | Disease | ~百万（OT，score≥0.1）| P1 |
| 13 | `HAS_STRUCTURE` | Protein | PDBEntry | ~234万 | P1 |
| 14 | `TESTED_IN` | Compound | ClinicalTrial | ~15万 | P1 |
| 15 | `STUDIES` | ClinicalTrial | Disease | ~数十万 | P1 |
| 16 | `METABOLIZED_BY` | Compound | Protein | ~9,000 | P1 |
| 17 | `TRANSPORTED_BY` | Compound | Protein | ~4,000 | P1 |
| 18 | `TARGETS` | Antibody | Protein | ~数千 | P1 |
| 19 | `HAS_INDICATION` | Antibody | Disease | ~数千 | P1 |
| 20 | `DEGRADES` | Compound | Protein | ~3.5万 | P1 |

**V3 不建的边（对比全量版）**：

| 不建的边 | 理由 | 替代查询方式 |
|---------|------|------------|
| `LOCATED_IN`（Protein → SubcellularLocation）| SubcellularLocation 降为标签，无需边 | `MATCH (p:Protein:Nucleus)` |
| `HAS_EC`（Protein → ECNumber）| ECNumber 降为属性 | `WHERE p.ec_number IS NOT NULL` |
| `ORTHOLOG_OF` | 初期只建人源，无鼠源扩充时此边无意义 | 按需扩充 |
| `COVALENTLY_TARGETS` | 专业性强，数量少（7,375），P2 推后 | 属性 `is_covalent=true` 过滤后走 `TARGETS` |
| `HAS_STRUCTURE`（Compound → PDBEntry）| 银层 entry_ligands 为空，无数据 | 待修复后补充 |
| `USES_GERMLINE`（Antibody → GermlineGene）| GermlineGene 不建，改为属性 | `p.heavy_v_gene` |
| `COMPOSED_OF` / `CARRIES`（ADC）| FK 全 NULL，数据质量低 | ADC 节点文本属性 |
| `ENCODED_BY`（AMP → Protein）| AMP 合并进 Protein，无需此边 | `:AMP` 标签直接过滤 |
| `HAS_DEPENDENCY`（CellLine → Gene）| CellLine 不建 | — |
| `INTERACTS_WITH`（Compound-Compound，DDI）| ~30万边 P2 推后，文本属性替代 | `drug_interactions` 银层直查 |
| `IS_A`（Pathway → Pathway）| Reactome 层级深，初期可暂不建 | 按需扩充 |

---

## 四、查询能力对比

| 查询场景 | V1 | V2 | V3 |
|---------|----|----|-----|
| 找某靶点的抑制剂 | ✅ | ✅ | ✅ |
| 某药物的副作用 | ⚠️ 属性列表 | ✅ | ⚠️ 属性列表 |
| 某通路上的所有蛋白 | ❌ 无 Pathway 节点 | ✅ | ✅ |
| GO 本体层级遍历 | ❌ 无层级边 | ✅ | ✅ |
| 某蛋白的 PDB 结构 | ❌ | ✅ | ✅ 轻量 |
| ADC 的抗体/弹头组成 | ❌ | ✅（FK 断联降级）| ✅（FK 断联降级）|
| 抗体的胚系基因注释 | ❌ | ✅ | ⚠️ 属性过滤 |
| 癌细胞系基因依赖性 | ❌ | ✅ | ❌ |
| ClinVar 突变-疾病关联 | ✅ 直接边 | ✅ | ✅ |
| 临床试验状态查询 | ⚠️ max_phase 属性 | ✅ | ✅ |
| 代谢酶 CYP 相互作用 | ✅ | ✅ | ✅ |
| 药物-药物相互作用（DDI）| ❌ | ✅ | ❌（推 P2）|

---

## 五、推荐落地顺序

```
Phase 1：V1 精简版（4节点 8边）
    目标：验证数据接驳链路，上线第一版 Agent 查询
    工期：短
    关键步骤：
        Protein + Compound + Disease + Variant 四类节点入库
        TARGETS + HAS_INDICATION + IS_A + CAUSES/ASSOCIATED_WITH 四条核心边

Phase 2：升级到 V3 均衡版（11节点 20边）
    目标：支持通路分析、临床试验、结构、抗体模态查询
    追加：GOTerm + Pathway + Gene + ClinicalTrial + Antibody + ADC + PDBEntry
    追加边：ANNOTATED_WITH + PARTICIPATES_IN + IS_A(GO) + ENCODES +
            HAS_VARIANT + TESTED_IN + STUDIES + METABOLIZED_BY +
            TRANSPORTED_BY + TARGETS(Antibody) + DEGRADES

Phase 3（按需）：V2 方向扩充
    选择性添加：GermlineGene + CellLine + SubcellularLocation(独立节点)
               + ECNumber(独立节点) + DDI 边 + ORTHOLOG_OF + CRISPR 依赖性
```

---

## 六、版本选择建议

| 场景 | 推荐 |
|------|------|
| 刚开始，快速验证 | **V1** |
| 生产环境，中等规模服务器（32-64 GB RAM）| **V3** |
| 科研平台，大型服务器（128 GB+ RAM）| **V2** |
| 只关注小分子药物，不涉及抗体/ADC | **V1 + METABOLIZED_BY** |
| 需要完整抗体模态（胚系基因/结构）| **V2** |
