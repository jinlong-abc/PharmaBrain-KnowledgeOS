# CellLine 银层扩展清单
# KG链接键: model_id（CellLine 节点主键）；基因查询用 gene_symbol
# 银层文件: data/silver/depmap.db
# 注意: 银层已预过滤（dependency ≥ 0.5，effect_score ≤ -0.5），只有"有依赖"的正例

---

GROUP 某细胞系的必需基因  →  gene_dependency + gene_effect
  触发: 还可以问"XX 细胞系依赖哪些基因"、"XX 细胞系的 CRISPR 筛选结果"
  字段: gene_symbol, probability（依赖概率，0.5-1.0）, effect_score（CERES评分，越负越依赖）
  SQL:
    SELECT gd.gene_symbol, gd.probability, ge.effect_score
    FROM gene_dependency gd
    LEFT JOIN gene_effect ge ON gd.model_id = ge.model_id AND gd.gene_symbol = ge.gene_symbol
    WHERE gd.model_id=?
      AND gd.probability >= 0.9
    ORDER BY gd.probability DESC
    LIMIT 50

---

GROUP 某基因在哪些细胞系中是必需的  →  gene_dependency + cell_lines
  触发: 还可以问"XX 基因/蛋白 在哪些癌症中是必需靶点"、"XX 基因的成药性"
  字段: cell_line_name, primary_disease, lineage, probability
  注意: 参数 ? 传入 gene_symbol（如 ERBB2），而非 model_id
  SQL:
    SELECT cl.cell_line_name, cl.primary_disease, cl.lineage, gd.probability
    FROM gene_dependency gd
    JOIN cell_lines cl ON gd.model_id = cl.model_id
    WHERE gd.gene_symbol=?
      AND gd.probability >= 0.9
      AND cl.primary_disease != 'Non-Cancerous'
    ORDER BY gd.probability DESC
    LIMIT 30

---

GROUP 泛癌必需基因统计（聚合）  →  gene_dependency + cell_lines
  触发: 还可以问"XX 基因是泛癌必需靶点吗"、"在多大比例的癌细胞系中有依赖"
  字段: n_dep_lines（有依赖的细胞系数）, pct_cancer_lines（百分比）, avg_prob（平均依赖概率）
  SQL:
    SELECT gd.gene_symbol,
           COUNT(DISTINCT gd.model_id) AS n_dep_lines,
           ROUND(AVG(gd.probability), 3) AS avg_prob,
           ROUND(100.0 * COUNT(DISTINCT gd.model_id) /
                 (SELECT COUNT(*) FROM cell_lines WHERE primary_disease != 'Non-Cancerous'), 1) AS pct_cancer_lines
    FROM gene_dependency gd
    JOIN cell_lines cl ON gd.model_id = cl.model_id
    WHERE gd.gene_symbol=?
      AND gd.probability >= 0.9
      AND cl.primary_disease != 'Non-Cancerous'
    GROUP BY gd.gene_symbol

---

## 不可查说明

- **基因表达量（gene_expression）**: 1,750 万行，不适合逐行查询；如需某基因在某谱系的表达，应查预聚合视图（需另行构建）
- **MSI 状态**: cell_lines.msi_status 全为 NULL，不可用
