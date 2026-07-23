"""
向量库配置：Qdrant 连接、Embedding 模型、Neo4j 连接、银层路径。
"""
from pathlib import Path

from config.settings import SILVER_DIR

# ── Qdrant ────────────────────────────────────────────────────────────────
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
QDRANT_TIMEOUT = 60

# ── Embedding 模型 ─────────────────────────────────────────────────────────
# 模型存放在项目目录下，避免每次联网检查 HuggingFace
_VECTOR_DIR = Path(__file__).parent
EMBED_MODEL_NAME = str(_VECTOR_DIR / "models" / "bge-m3")  # 本地路径
EMBED_VECTOR_SIZE = 1024
EMBED_BATCH_SIZE = 64          # GPU batch，根据显存调整
EMBED_MAX_LENGTH = 512         # token 截断长度

# ── Neo4j ─────────────────────────────────────────────────────────────────
NEO4J_URI      = "bolt://localhost:7687"
NEO4J_USER     = "neo4j"
NEO4J_PASSWORD = "pharma2026"

# ── 银层 SQLite 路径 ───────────────────────────────────────────────────────
SILVER_OPENTARGETS_DB = SILVER_DIR / "opentargets.db"
SILVER_DRUGBANK_DB    = SILVER_DIR / "drugbank.db"
SILVER_KEGG_DB        = SILVER_DIR / "kegg.db"
SILVER_GWAS_DB        = SILVER_DIR / "gwas.db"
SILVER_ADCDB_DB       = SILVER_DIR / "adcdb.db"

# ── 集合名称注册表 ─────────────────────────────────────────────────────────
COLLECTION_NAMES = [
    "proteins",
    "compounds",
    "diseases",
    "go_terms",
    "pathways",
    "side_effects",
    "antibodies",
    "clinical_trials",
    "variants",
    "adcs",
]
