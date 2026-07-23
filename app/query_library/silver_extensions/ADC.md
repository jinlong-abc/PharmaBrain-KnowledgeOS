# ADC 银层扩展清单
# KG链接键: adc_id
# 银层文件: data/silver/adcdb.db

---

GROUP 适应症列表  →  adc_indications
  触发: 还可以问"XX ADC 用于哪些适应症/癌种/疾病"
  字段: indication（347种唯一适应症文本）
  SQL:
    SELECT indication
    FROM adc_indications
    WHERE adc_id=?
    ORDER BY indication

---

GROUP 关联临床试验  →  adc_bioactivities
  触发: 还可以问"XX ADC 有哪些临床试验"、"NCT 号"
  字段: nct_number（NCT 注册号）
  SQL:
    SELECT nct_number
    FROM adc_bioactivities
    WHERE adc_id=?
      AND nct_number IS NOT NULL
  备注: 可用返回的 nct_number 进一步查 clinicaltrials.db 获取试验详情

---

GROUP 抗体组件（低精度文本匹配）  →  antibodies
  触发: 还可以问"XX ADC 的抗体是什么"、"重链/轻链序列"
  字段: name（抗体名）, heavy_chain_seq, light_chain_seq
  ⚠️ adcs 主表的 antibody_id FK 全为 NULL，只能通过 ADC 名称包含抗体名做文本匹配，可能误匹配或漏匹配
  SQL:
    SELECT ab.name AS antibody_name, ab.heavy_chain_seq, ab.light_chain_seq
    FROM antibodies ab
    WHERE LOWER(?) LIKE '%' || LOWER(ab.name) || '%'
  注意: 参数 ? 传入 adcs.adc_name（ADC全名），而非 adc_id

---

## 已迁移至知识图谱（KG）直接查询

以下内容已通过 ADCdb HTML 解析导入 KG，**请使用 03_adc 模板查询，勿在银层查找**：
- **载荷（Payload）名称/机制**: `(ADC)-[:CARRIES]->(Payload)` 关系，使用模板 ADC-2 或 ADC-4
- **连接子（Linker）名称**: ADC 节点属性 `linker_name`，使用模板 ADC-3 或 ADC-4
- **DAR 值**: ADC 节点属性 `dar`，使用模板 ADC-3 或 ADC-4
- **靶点**: `(ADC)-[:TARGETS]->(Protein)` 关系，使用模板 ADC-1 或 ADC-4
