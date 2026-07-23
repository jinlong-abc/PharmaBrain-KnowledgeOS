# Variant 银层扩展清单
# KG链接键: variation_id（Variant 节点主键）
# 银层文件: data/silver/clinvar.db

---

GROUP 致病性关联疾病列表  →  variant_conditions
  触发: 还可以问"这个变异与哪些疾病相关"、"致病性"、"临床意义"
  字段: condition_name（疾病名）, clinical_significance（完整分类文本）, clinsig_simple（-1良性/0不确定/1致病）
  SQL:
    SELECT condition_name, clinical_significance, clinsig_simple
    FROM variant_conditions
    WHERE variation_id=?
    ORDER BY clinsig_simple DESC, condition_name
  输出提示: clinsig_simple=1 为致病/可能致病，0 为意义不明，-1 为良性/可能良性

---

GROUP 高质量致病性关联（过滤版）  →  variant_conditions + variants
  触发: 还可以问"可靠的"致病性证据、过滤低质量变异
  字段: condition_name, clinical_significance, review_stars（审核质量）
  SQL:
    SELECT vc.condition_name, vc.clinical_significance, v.review_stars, v.num_submitters
    FROM variant_conditions vc
    JOIN variants v ON vc.variation_id = v.variation_id
    WHERE vc.variation_id=?
      AND v.review_stars >= 2
      AND vc.clinsig_simple = 1
    ORDER BY v.review_stars DESC

---

## 不可查说明

- **文献引用**: variant_citations 表为空表（未导入），不可用
- **review_stars / num_submitters**: 已在 KG Variant 节点属性中，银层查询仅作补充过滤用
