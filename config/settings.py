from pathlib import Path

# 项目根目录（即本文件的父目录的父目录）
BASE_DIR = Path(__file__).parent.parent

# 铜层：原始文件存储目录（不可变，只进不出）
RAW_DIR = BASE_DIR / "data" / "raw"

# 银层：SQLite 数据库目录
SILVER_DIR = BASE_DIR / "data" / "silver"

# 金层：各产出目录
GOLD_DIR = BASE_DIR / "gold"
GOLD_KG_CSV_DIR = GOLD_DIR / "kg" / "csv"
