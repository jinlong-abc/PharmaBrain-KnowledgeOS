# PharmaBrain KnowledgeOS — kg_test1

基于 27 个银层 SQLite 数据库构建的测试知识图谱，支持化合物/蛋白质/疾病的全信息 Markdown 报告查询。

## 文件结构

```
kg_test1/
├── config.py        # 路径与构建参数配置
├── build_kg.py      # ETL：银层 SQLite → NetworkX 图谱（pickle）
├── queries.py       # 查询接口（图遍历 + SQL 直查回退）
├── report.py        # Markdown/PDF 报告渲染器
├── main.py          # CLI 入口
├── examples.py      # 内置示例查询
├── kg_graph.pkl     # 已构建的图谱（运行 build 后生成）
└── reports/         # 输出报告目录
```

## 知识图谱结构

| 节点类型     | 主键           | 来源            | 规模（快速模式）|
|-------------|---------------|-----------------|---------------|
| Protein     | uniprot_id    | UniProt         | ~20,416       |
| Compound    | inchi_key     | ChEMBL          | 5,000 / 全量   |
| Disease     | disease_id    | Open Targets    | ~46,960       |
| GOTerm      | go_id         | GO              | ~38,739       |
| Pathway     | pathway_id    | Reactome        | ~2,848        |

| 边类型              | 方向              | 来源                | 规模（快速模式）|
|--------------------|------------------|---------------------|--------------|
| TARGETS            | Compound→Protein | ChEMBL + BindingDB  | ~38,344      |
| INTERACTS_WITH     | Protein↔Protein  | STRING(≥700/900)    | ~191,832     |
| ANNOTATED_WITH     | Protein→GOTerm   | GO                  | ~1,593,446   |
| PARTICIPATES_IN    | Protein→Pathway  | Reactome            | ~46,176      |
| HAS_INDICATION     | Compound→Disease | ChEMBL              | 完整模式有效  |
| ASSOCIATED_WITH    | Protein→Disease  | Open Targets        | 完整模式有效  |

## 快速开始

```bash
# 使用 conda base 环境（含 networkx、pandas）
conda run -n base python main.py

# 1. 构建图谱
conda run -n base python main.py build --quick   # 快速模式（~8 分钟，5000 化合物）
conda run -n base python main.py build           # 完整模式（更多化合物，更长时间）

# 2. 查询并生成报告
conda run -n base python main.py query compound CHEMBL941       # 伊马替尼
conda run -n base python main.py query compound imatinib        # 按名称查询
conda run -n base python main.py query protein EGFR             # 基因名查询
conda run -n base python main.py query protein P00533           # UniProt ID 查询
conda run -n base python main.py query disease "lung cancer"    # 疾病关键词查询

# 生成 PDF（需要系统安装 pandoc + texlive-xetex）
conda run -n base python main.py query compound CHEMBL941 --pdf

# 3. 模糊搜索
conda run -n base python main.py search imatinib
conda run -n base python main.py search EGFR

# 4. 运行示例
conda run -n base python main.py examples --quick   # 前 3 个示例
conda run -n base python main.py examples           # 全部示例
```

## 报告内容

### 化合物报告（Compound）
- 基本信息：名称、ChEMBL ID、InChIKey、开发阶段、SMILES
- 外部数据库 ID（UniChem：DrugBank、PubChem、ChEBI 等）
- **已知靶点**（ChEMBL + BindingDB，按活性值排序）
- **适应症**（ChEMBL drug_indications）
- **副作用**（SIDER + DrugCentral）
- **临床试验**（ClinicalTrials.gov）
- PROTAC 降解活性数据（PROTAC-DB，若为降解剂）
- 相关 PDB 结构（通过靶点蛋白）
- 靶点间蛋白互作网络（STRING）

### 蛋白质报告（Protein）
- 基本信息：UniProt ID、基因名、蛋白质名、物种、序列长度、亚细胞定位
- **GO 功能注释**（分 BP/MF/CC，含证据码）
- **参与通路**（Reactome）
- **PPI 互作伙伴**（STRING，高置信度）
- **靶向化合物**（ChEMBL + BindingDB）
- **疾病关联**（Open Targets，含遗传/药物/文献评分）
- **ClinVar 已知致病变异**
- **PDB 三维结构**
- **DepMap 癌细胞依赖性**

### 疾病报告（Disease）
- 基本信息：疾病 ID、名称、治疗领域
- **关联靶点**（Open Targets 评分排序）
- **相关药物**（已上市 + 临床阶段）
- **临床试验**（ClinicalTrials.gov）
- **相关致病变异**（ClinVar）

## PDF 生成

```bash
# 安装依赖（Ubuntu/Debian）
sudo apt install pandoc texlive-xetex fonts-noto-cjk

# 查询时添加 --pdf 标志
conda run -n base python main.py query compound CHEMBL941 --pdf
```

## 数据来源

银层数据库位于：`/data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试/data/silver/`

| 数据库         | 用途                  |
|---------------|----------------------|
| uniprot.db    | 蛋白质节点 + 属性      |
| chembl.db     | 化合物、活性、适应症   |
| bindingdb.db  | 补充结合亲和力数据     |
| go.db         | GO 功能注释           |
| reactome.db   | 通路数据              |
| string.db     | 蛋白质互作网络        |
| opentargets.db| 疾病节点 + 基因-疾病关联|
| clinvar.db    | 遗传变异              |
| sider.db      | 药物副作用            |
| drugcentral.db| 药物信息 + 不良反应   |
| clinicaltrials.db | 临床试验          |
| pdb.db        | 三维结构              |
| protacdb.db   | PROTAC 降解剂活性     |
| depmap.db     | 癌细胞基因依赖性      |
| unichem.db    | 跨库 ID 映射          |
