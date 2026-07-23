当前状态：
config.py、text_builder/base.py、indexer/base.py — 框架
10 个 text_builder/*.py — 文本生成逻辑
10 个 indexer/*.py — 薄包装层
run_index.py — CLI 入口
下一步，先安装依赖并启动 Qdrant，然后用 --dry-run 验证文本生成：


# 安装依赖
pip install qdrant-client sentence-transformers neo4j

# 启动 Qdrant
docker run -d \
  --name pharmabrain-qdrant \
  -p 6333:6333 \
  -v $(pwd)/data/qdrant:/qdrant/storage \
  qdrant/qdrant:latest

# 先用 dry-run 验证文本质量（只看前10条）
python -m gold.vector.run_index --dry-run --only proteins --limit 10

# 本地电脑访问服务器7474端口
ssh -L 7474:localhost:7474 -L 7687:localhost:7687 wjl@10.3.7.232
