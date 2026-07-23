# 数据库统计方案
总体设想：
    尽量发挥多数据库联动优势 ==> 进行置信度评估筛选（整体统计分析） ==> 用于模型训练
                                           ↓
                                  用于构建知识库llm加agent

## 维度1:基础规模（数据量够不够）
### 有哪些实体
1、各表实体有哪些
    （基因、蛋白、疾病、药物、化合物、突变、通路、结构等）
2、实体去重
3、每种实体的数量
注意：实体统一（例如：protein-->Uniprot、compound-->InChiKey）
### 实体间有那些关系类型
例如：
    | relation        | subject  | object  |
    |-----------------|----------|---------|
    | targets         | compound | protein |
    | interacts_with  | protein  | protein |
    | participates_in | protein  | pathway |
    | associated_with | gene     | disease |
    | treats          | drug     | disease |
    | causes          | variant  | disease |
### 基础网络规模
1、总共多少个节点
2、总共多少条边
3、总共多少种关系

## 维度2：理解网络的拓扑形状
1、度分布：平均、最大、最小、中位数
2、组件结构：网络是否碎片化（connected components、largest component size）
3、关系密度：例如：理论最大（compound * protein）、实际（observed edges）

## 维度3：跨实体结构
理解知识结构
例如：
    |          | Gene | Protein  | Disease | Compound | Pathway |
    |----------|------|----------|---------|----------|---------|
    | Gene     | —    | encode   | assoc   | —        | —       |
    | Protein  | —    | interact | —       | bind     | pathway |
    | Disease  | —    | —        | —       | treat    | pathway |
    | Compound | —    | bind     | treat   | —        | —       |

## 维度4：证据质量分析
这些关系靠谱吗？
1、证据来源：chembl、drugbank、string、reactome、clinvar
    统计：
    | relation | source | count |
2、实验类型
    例如：binding assay、crystal structure、text mining、prediction、curated
3、置信度
    例如：STRING（score 0–1000）、ClinVar（致病、可能致病、意义不明）
    统计：confidence distribution

## 维度5：可学习性分析
这些数据适合训练什么模型
1、关系样本量
    例如：compound-->protein样本5M edges适合训练相互关系
          drug-->disease只有几千不适合训练
2、正负样本比例
    计算class imbalance
3、可推理路径
    例如：compound → protein → pathway
          compound → protein → disease
          compound → protein → protein → disease

## 维度5：信息流分析
这个图能不能做发现
1、多跳路径数量：drug → target → pathway → disease
2、路径覆盖：例如：多少 disease 能连接到 protein
                  多少 compound 能连接到 pathway
3、图可达性：平均 shortest path