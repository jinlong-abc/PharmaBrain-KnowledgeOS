# PharmaBrain KnowledgeOS — 使用与维护手册

## 目录

1. [系统架构概览](#系统架构概览)
2. [依赖服务确认](#依赖服务确认)
3. [启动 UI 服务](#启动-ui-服务)
4. [首次登录与邀请码](#首次登录与邀请码)
5. [日常使用说明](#日常使用说明)
6. [配置修改](#配置修改)
7. [管理后台操作](#管理后台操作)
8. [停止与重启](#停止与重启)
9. [日志排查](#日志排查)
10. [常见问题](#常见问题)

---

## 系统架构概览

```
用户浏览器
    │
    ▼
Gradio UI（端口 7860）         ← 本 app/ 模块
    │
    ├── LLM（DeepSeek / Qwen / Claude / OpenAI）  ← 远程 API
    ├── Neo4j（bolt://localhost:7687）             ← 知识图谱
    ├── Qdrant（localhost:6333）                   ← 向量数据库
    └── SQLite（app/db/pharma_users.db）           ← 用户/邀请码/日志
```

查询策略级联顺序（auto 模式）：
```
模板匹配（C） → 图遍历+向量（A） → LLM 生成 Cypher（B） → 纯向量检索
```

---

## 依赖服务确认

启动 UI 之前，请确认 Neo4j 和 Qdrant 已在运行。

**检查 Neo4j：**
```bash
# 测试连接（密码见 app/config.yaml → neo4j.password）
python -c "
from neo4j import GraphDatabase
d = GraphDatabase.driver('bolt://localhost:7687', auth=('neo4j', 'YOUR_NEO4J_PASSWORD'))
with d.session() as s:
    cnt = s.run('MATCH (n) RETURN count(n) as c').single()['c']
print(f'Neo4j OK，节点数：{cnt}')
d.close()
"
```

**检查 Qdrant：**
```bash
curl -s http://localhost:6333/healthz
# 返回 {"title":"qdrant - vector search engine",...} 即正常
```

如果服务未启动，按对应服务的启动脚本操作（Neo4j / Qdrant 不在本模块管理范围内）。

---

## 启动 UI 服务

所有命令在项目根目录（`奖章架构尝试/`）下执行。
### 服务器端用nohup启动服务
nohup /data/miniconda3/envs/knowledgeos/bin/python -u -m app.ui.app > logs/ui.log 2>&1 &
echo "PID: $!"

### 前台启动（调试用）
```bash
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
conda activate knowledgeos
python -m app.ui.app
```
日志直接打印到终端，`Ctrl+C` 停止。

### 后台启动（SSH 断开不中断）
#### 首先关闭原始的app
```bash
ps aux | grep -E "(gradio|uvicorn|python.*main|python.*app)" | grep -v grep
kill xxxxxxx
```
#### 然后开始新的app
```bash
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
conda activate knowledgeos
nohup python -u -m app.ui.app > /tmp/pharma_ui.log 2>&1 &
echo "PID: $!"
```

启动后访问：`http://<服务器IP>:7860`

**验证已启动：**
```bash
tail -5 /tmp/pharma_ui.log
# 正常输出：* Running on local URL:  http://0.0.0.0:7860
ps aux | grep "python.*app.ui"
```

---

## 首次登录与邀请码

### 默认管理员账号

系统首次启动时自动创建：

| 字段   | 值         |
|--------|------------|
| 用户名 | `admin`    |
| 密码   | `admin123` |

**首次登录后请立即在管理后台修改密码（目前通过数据库直接操作）：**
```bash
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
conda activate knowledgeos
python -c "
from app.db import get_conn
import bcrypt
new_pw = bcrypt.hashpw(b'你的新密码', bcrypt.gensalt()).decode()
with get_conn() as conn:
    conn.execute('UPDATE users SET password_hash=? WHERE username=\"admin\"', (new_pw,))
    conn.commit()
print('密码已更新')
"
```

### 生成邀请码（命令行方式）

新用户注册需要邀请码，管理员通过以下方式生成：

**方法一：命令行**
```bash
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
conda activate knowledgeos
python -c "
from app.db import generate_invite_codes
codes = generate_invite_codes('admin', count=5)  # 生成5个
for c in codes:
    print(c)
"
```

**方法二：管理后台 UI**
1. 用 `admin` 账号登录
2. 切换到「🛡 管理后台」Tab
3. 选择「🎟 邀请码」Tab
4. 拖动滑块设置数量，点击「生成邀请码」
5. 复制生成的邀请码发给新用户

### 新用户注册流程

1. 打开 `http://<服务器IP>:7860`
2. 切换到「注册（需邀请码）」Tab
3. 填写用户名、密码（至少6位）、邀请码
4. 点击「注册」→ 提示成功后切回「登录」Tab 登录

每个邀请码只能使用一次。

---

## 日常使用说明

### 查询策略选择

| 策略          | 适用场景     | 说明                             |
|---------------|--------------|----------------------------------|
| 🤖 auto（推荐） | 所有查询     | 自动级联：模板→图遍历→Cypher→向量 |
| 📋 template   | 标准化问题   | 匹配预定义查询模板，速度快、准确   |
| 🕸 graph      | 关系探索     | 向量定位节点后图遍历扩展邻居     |
| ⚡ cypher      | 精确结构查询 | LLM 生成 Cypher 直接查图数据库   |
| 🔍 vector     | 语义相似搜索 | 纯向量检索，适合模糊语义问题      |

### LLM 提供商选择

| 提供商   | 模型              | 特点                            |
|----------|-------------------|---------------------------------|
| deepseek | deepseek-chat     | 默认，性价比高，中文支持好        |
| qwen     | qwen-max          | 阿里云，需配置 QWEN_API_KEY      |
| claude   | claude-sonnet-4-6 | 推理强，需配置 ANTHROPIC_API_KEY |
| openai   | gpt-4o            | 需配置 OPENAI_API_KEY           |

### 适合查询的问题类型

- `EGFR靶点有哪些已上市药物？`
- `HER2靶点有哪些ADC药物？`
- `曲妥珠单抗的作用靶点是什么？`
- `乳腺癌相关的临床试验有哪些？`
- `KRAS G12C突变有哪些抑制剂？`

### 导出结果

查询完成后，在左侧选择格式点击「📥 下载结果」：

| 格式     | 内容                         |
|----------|------------------------------|
| CSV      | 原始数据表格，适合 Excel 打开 |
| Excel    | 含摘要+数据两个 Sheet        |
| JSON     | 完整结构化数据，含所有字段    |
| Word     | 格式化报告文档               |
| Markdown | 文本报告，适合粘贴到笔记      |

---

## 配置修改

配置文件：`app/config.yaml`

### 更换 LLM API Key
```yaml
llm:
  providers:
    deepseek:
      api_key: YOUR_API_KEY   # 直接替换
    qwen:
      api_key: YOUR_API_KEY
```

修改后**无需重启**，UI 切换提供商时会实时读取。

### 修改 Neo4j 连接
```yaml
neo4j:
  uri: bolt://localhost:7687
  user: neo4j
  password: YOUR_NEO4J_PASSWORD           # 修改为实际密码
```

修改后需重启服务。

### 修改端口
```yaml
server:
  ui_port: 7860    # 改为其他端口后重启
  host: 0.0.0.0    # 改为 127.0.0.1 则只允许本机访问
```

### 调整检索参数
```yaml
retrieval:
  vector_top_k: 5     # 向量检索返回条数，越大越慢但覆盖更广
  graph_max_depth: 2  # 图遍历跳数，2 通常足够
  cypher_retry: 2     # Cypher 生成失败重试次数
```

---

## 管理后台操作

用 `admin` 账号登录后可见「🛡 管理后台」Tab。

### 用户列表
- 查看所有用户的注册时间、查询次数、Token 消耗
- 点击「刷新」获取最新数据

### 邀请码管理
- 查看所有邀请码状态（已使用/未使用）
- 生成新邀请码

### Token 消耗统计
- 按用户统计输入/输出 Token 数量
- 用于监控 LLM API 费用

### 查询日志
- 最近 200 条所有用户的查询记录
- 含问题、策略、耗时、结果数量

### 命令行查询数据库（高级）
```bash
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
sqlite3 app/db/pharma_users.db

# 常用 SQL
.tables                            -- 查看所有表
SELECT * FROM users;               -- 查看所有用户
SELECT * FROM invite_codes;        -- 查看邀请码
SELECT * FROM query_logs ORDER BY created_at DESC LIMIT 20;  -- 最近查询
.quit
```

---

## 停止与重启

### 停止服务
```bash
# 找到进程 PID
ps aux | grep "python.*app.ui" | grep -v grep

# 终止进程
kill <PID>

# 或一键停止
ps aux | grep "python.*app.ui" | grep -v grep | awk '{print $2}' | xargs kill
```

### 重启服务
```bash
# 停止后重新后台启动
cd /data/wjl/movable/DATA_code/PharmaBrain/KnowledgeOS/奖章架构尝试
conda activate knowledgeos
nohup python -u -m app.ui.app > /tmp/pharma_ui.log 2>&1 &
echo "PID: $!"
```

---

## 日志排查

### 查看实时日志
```bash
tail -f /tmp/pharma_ui.log
```

### 常见错误与处理

| 错误信息                                        | 原因               | 解决方法                                 |
|-------------------------------------------------|--------------------|------------------------------------------|
| `ModuleNotFoundError: No module named 'gradio'` | conda 环境未激活   | `conda activate knowledgeos` 后重启      |
| `Neo.ClientError.Security.Unauthorized`         | Neo4j 密码错误     | 检查 `config.yaml` 中 `neo4j.password`   |
| `Connection refused` (Qdrant)                   | Qdrant 未启动      | 启动 Qdrant 服务                         |
| `There is no current event loop`                | 旧版事件循环冲突   | 已修复，确保代码最新                      |
| `'LLMResponse' object has no attribute 'strip'` | LLM 返回值使用错误 | 已修复，确保代码最新                      |
| `数据库中暂无相关记录`                          | 查询无结果         | 尝试切换策略为 `vector`，或换用不同关键词 |

---

## 常见问题

**Q：登录后看不到查询界面，只显示"登录后加载查询界面..."**
A：刷新页面，如仍有问题重启服务器。

**Q：查询很慢**
A：首次查询会加载 bge-m3 向量模型（约 10 秒）。之后查询会复用已加载的模型，速度正常。可在 `config.yaml` 将 `vector_top_k` 调小。

**Q：邀请码在哪里看**
A：管理后台 → 邀请码 Tab → 刷新列表，或用命令行查询 SQLite（见上）。

**Q：如何添加新的查询模板**
A：在 `app/query_library/` 目录下新建或编辑 `.md` 文件，并更新 `00_index.md` 中的目录表。格式参考现有文件。

**Q：向量搜索结果不准**
A：向量数据库基于 bge-m3 嵌入，使用中英文混合效果最好。纯中文问题建议同时带上英文术语，如"HER2（ERBB2）"。

**Q：如何查看某个用户的所有历史记录**
A：
```bash
sqlite3 app/db/pharma_users.db \
  "SELECT l.created_at, l.question, l.strategy, l.duration_ms
   FROM query_logs l JOIN users u ON l.user_id=u.id
   WHERE u.username='目标用户名'
   ORDER BY l.created_at DESC LIMIT 50;"
```

**Q：API Key 费用怎么监控**
A：管理后台「Token 消耗统计」Tab 可查看各用户 Token 累计用量。DeepSeek 约 ¥0.002/千 Token，参考官方定价估算费用。
