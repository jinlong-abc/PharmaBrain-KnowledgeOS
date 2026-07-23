# 查询库目录

> LLM 请根据用户问题选择 1-3 个最相关的章节文件名（不含扩展名）。

| 文件名 | 适用问题类型 |
|--------|------------|
| 01_drug_target | 某个靶点有哪些药物（化合物/ADC/抗体）；某药物靶向哪些蛋白；药物活性数据；靶点别名需先转换为标准基因名（如TNF-α受体→TNFRSF1A/TNFRSF1B，HER2→ERBB2） |
| 02_disease_drug | 某疾病有哪些治疗药物；某药物用于哪些适应症 |
| 03_adc | ADC 药物查询：查靶点/payload/linker/DAR；按靶点、payload类型、临床期、药物状态筛选 |
| 04_clinical_trial | 临床试验查询：按靶点/基因找临床试验（CT-7）；按适应症/关键词、期数、状态筛选；已知药物或NCT号查试验；"XXX靶点有哪些上临床的药物" |
| 05_protein_info | 蛋白质功能信息：通路、GO功能、亚细胞定位、相互作用蛋白 |

---

## 银层扩展规则

KG 只存储核心字段，部分实体在银层数据库中有更丰富的细节。
`silver_extensions/` 目录下每个文件对应一种 KG 实体类型，记录可从银层补充查询的维度。

### 执行逻辑

**第一步：KG 查询（必做）**
按上方模板正常执行 Cypher，返回基础结果。

**第二步：检查银层扩展（KG 返回结果后）**
若查询结果涉及以下实体，检查对应扩展文件是否存在：

| KG 实体 | 扩展文件 | 银层有但 KG 没有的内容 |
|---------|---------|----------------------|
| ADC | silver_extensions/ADC.md | 适应症列表、关联临床试验NCT号、抗体名/序列（文本匹配，低精度）；靶点/payload/linker/DAR 已在KG中直接可查 |
| PROTAC | silver_extensions/PROTAC.md | DC50/Dmax 活性、warhead、E3 配体详情 |
| Compound | silver_extensions/Compound.md | 不良反应频率、药理学属性、PDB 配体结构 |
| ClinicalTrial | silver_extensions/ClinicalTrial.md | 干预措施描述、MeSH 术语 |
| Variant | silver_extensions/Variant.md | 审核状态、提交者数、文献引用 |
| CellLine | silver_extensions/CellLine.md | 基因敲除效应分数、依赖性概率、表达量 |

**第三步：粗/细响应策略**

- **用户只问基础信息**（如"Trastuzumab deruxtecan 是什么药"）：
  返回 KG 结果，末尾附加一句：
  > 银层中还有可查询的详细数据：[列出该实体扩展文件中的 GROUP 名称]。如需查询请告知。

- **用户明确要细节**（如"它的载荷是什么"、"DAR 值多少"、"生物活性数据"）：
  读取对应扩展文件，用文件中的 SQL 模板查询银层，将结果合并回答。

- **用户问全部信息**（如"给我完整介绍"、"详细信息"）：
  KG 结果 + 所有 GROUP 的银层查询结果一并返回。

### 注意事项

- 银层 SQL 中的 `?` 替换为 KG 查询返回的对应链接键值（如 `adc_id`）。
- 若银层查询无结果（该条目无对应记录），静默跳过，不报错。
- 不要将银层字段写入 KG，扩展查询只在运行时发生。
