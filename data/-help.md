# 查看有几张表
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试/data/silver
sqlite3 chembl.db ".tables"

# 看表总共多少行
sqlite3 xxxx.db "SELECT COUNT(*) FROM 表名"
sqlite3 chembl.db "SELECT COUNT(*) FROM targets"

# 查看样例
sqlite3 xxxx.db "SELECT * FROM 表名 LIMIT 行数"
sqlite3 chembl.db "SELECT * FROM targets LIMIT 5"