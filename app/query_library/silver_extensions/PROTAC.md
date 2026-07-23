# PROTAC 银层扩展清单
# KG链接键: inchikey（Compound 节点主键）
# 银层文件: data/silver/protacdb.db

---

GROUP 降解活性数据  →  protac_bioactivities
  触发: 还可以问"DC50"、"Dmax"、"降解效率"、"E3 连接酶"、"XX PROTAC 降解哪个蛋白"
  字段: uniprot_id（靶蛋白）, target_name, e3_ligase, dc50_nm, dmax_pct, ic50_cellular_nm, cell_line
  ⚠️ dc50_nm 仅 12.8% 有值，dmax_pct 仅 8.4% 有值；大量记录只有定性活性无定量数据
  SQL:
    SELECT p.uniprot_id, p.target_name, p.e3_ligase,
           p.dc50_nm, p.dmax_pct, p.ic50_cellular_nm, p.cell_line, p.article_doi
    FROM protacs pr
    JOIN protac_bioactivities p ON pr.protac_id = p.protac_id
    WHERE pr.inchikey=?
      AND p.uniprot_id IS NOT NULL
    ORDER BY p.dc50_nm ASC NULLS LAST

---

GROUP 靶蛋白覆盖（按靶点查 PROTAC）  →  protac_bioactivities
  触发: 还可以问"靶向 XX 蛋白的 PROTAC 有哪些"
  字段: protac_id, name（24%有值）, inchikey, e3_ligase, dc50_nm, dmax_pct
  注意: 参数 ? 传入 uniprot_accession，而非 inchikey
  SQL:
    SELECT pr.protac_id, pr.name, pr.inchikey, pr.mw,
           p.e3_ligase, p.dc50_nm, p.dmax_pct
    FROM protac_bioactivities p
    JOIN protacs pr ON p.protac_id = pr.protac_id
    WHERE p.uniprot_id=?
    ORDER BY p.dc50_nm ASC NULLS LAST

---

## 不可查说明

以下内容因无显式 FK 无法直接关联：
- **Warhead/Linker/E3配体结构**: protacs 表无 FK 指向 warheads/linkers/e3_ligands，无法直接查某 PROTAC 的三元组件
- **组件反查**: 可通过 SMILES 子结构匹配实现，但复杂度高，银层不直接支持
