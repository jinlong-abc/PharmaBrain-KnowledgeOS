"""
kg_test1 配置文件
所有路径、阈值、构建参数集中管理
"""
import os

# ── 路径 ──────────────────────────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
SILVER_DIR = "/data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试/data/silver"
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
KG_PICKLE   = os.path.join(BASE_DIR, "kg_graph.pkl")

def silver(name: str) -> str:
    """返回银层数据库的完整路径，name 不含 .db 后缀"""
    return os.path.join(SILVER_DIR, f"{name}.db")

# ── 构建参数 ──────────────────────────────────────────────────────────────────
# STRING PPI
STRING_SCORE_MIN = 700          # 高置信度 PPI（0-1000）

# ChEMBL 活性
CHEMBL_CONFIDENCE_MIN = 6       # 直接单靶点数据（0-9）
CHEMBL_ACTIVITY_TYPES = {       # 保留的活性类型
    "IC50", "Ki", "Kd", "EC50", "Potency", "Inhibition"
}

# Open Targets 关联
OT_SCORE_MIN = 0.1              # 最低总评分（0-1）

# 规模限制（None = 不限制）
MAX_COMPOUNDS = None            # 化合物节点数上限
MAX_PPI_EDGES = None            # PPI 边数上限（测试时可设 500000）

# ── Python 解释器 ─────────────────────────────────────────────────────────────
PYTHON = "/data/miniconda3/bin/python"  # conda base 中有 networkx/pandas
