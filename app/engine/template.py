"""
策略 C：查询库模板加载与匹配。

工作流程：
  1. 启动时扫描 query_library/ 目录，读取所有 .md 文件
  2. 构建"目录索引"（00_index.md 的摘要）
  3. 用户查询时：LLM 读目录 → 选章节 → 读详情 → 提取参数 → 执行 Cypher
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from neo4j import GraphDatabase

from app.config import get_config
from app.llm.base import BaseLLMProvider

_LIBRARY_DIR = Path(__file__).parent.parent / "query_library"

_SELECT_SYSTEM = """你是一个药学知识图谱查询助手。根据用户问题和查询库目录，判断哪些查询模板可能有用。

返回 JSON 格式：{"selected": ["文件名1", "文件名2"]}
- 选 1-3 个最相关的文件名（不含路径和扩展名）
- 如果没有合适的模板，返回 {"selected": []}
- 只返回 JSON，不要其他内容
"""

_EXTRACT_SYSTEM = """你是一个参数提取助手。根据查询模板文档和用户问题，提取参数并生成完整的 Cypher 语句。

返回 JSON 格式：
{
  "template_id": "模板ID（如 DT-1）",
  "params": {"参数名": "参数值"},
  "cypher": "填好参数后的完整 Cypher 语句"
}

【重要】cypher 字段规则：
1. 将模板中所有 $参数名 替换为带引号的字面量值，如 $gene_name → 'STAT3'
2. 将模板中所有占位符（如 GENE_NAME_PLACEHOLDER、DISEASE_KEYWORD_PLACEHOLDER 等）替换为实际值
3. 最终 cypher 中不能含有任何 $ 符号、任何 _PLACEHOLDER 字样
4. 错误：WHERE p.gene_name CONTAINS $gene_name
5. 正确：WHERE p.gene_name CONTAINS 'STAT3'
6. 只返回 JSON，不要其他内容
"""


class TemplateMatchError(Exception):
    pass


class TemplateEngine:

    def __init__(self, llm: BaseLLMProvider, driver=None):
        self.llm = llm
        cfg = get_config()
        self._driver = driver or GraphDatabase.driver(
            cfg["neo4j"]["uri"],
            auth=(cfg["neo4j"]["user"], cfg["neo4j"]["password"]),
        )
        self._index_text: str = self._load_index()
        self._chapters: dict[str, str] = self._load_chapters()

    def _load_index(self) -> str:
        idx = _LIBRARY_DIR / "00_index.md"
        if idx.exists():
            return idx.read_text(encoding="utf-8")
        # 自动从文件名生成简单目录
        files = sorted(_LIBRARY_DIR.glob("[0-9]*.md"))
        lines = [f"- {f.stem}: {f.name}" for f in files if f.name != "00_index.md"]
        return "查询库目录：\n" + "\n".join(lines)

    def _load_chapters(self) -> dict[str, str]:
        chapters = {}
        for md in _LIBRARY_DIR.glob("[0-9]*.md"):
            if md.name == "00_index.md":
                continue
            chapters[md.stem] = md.read_text(encoding="utf-8")
        return chapters

    async def query(self, question: str, entity_context: str = "") -> dict:
        """
        主入口。

        返回：
          {
            "template_id":  使用的模板 ID,
            "cypher":       执行的 Cypher,
            "params":       提取的参数,
            "rows":         查询结果,
            "source":       "template",
          }

        无匹配时抛出 TemplateMatchError。
        """
        # 第一步：选章节
        selected = await self._select_chapters(question, entity_context)
        if not selected:
            raise TemplateMatchError("没有找到匹配的查询模板")

        # 第二步：读详情 + 提取参数 + 填充 Cypher
        chapter_text = "\n\n---\n\n".join(
            self._chapters[s] for s in selected if s in self._chapters
        )
        extraction = await self._extract_and_fill(question, chapter_text, entity_context)

        cypher = extraction.get("cypher", "")
        if not cypher:
            raise TemplateMatchError("参数提取失败，无法生成查询语句")

        # 强制去除末尾 LIMIT N
        cypher = re.sub(r'\s+LIMIT\s+\d+\s*$', '', cypher.strip(), flags=re.IGNORECASE)

        # 检测残留参数占位符（$参数 或 _PLACEHOLDER 字样）
        if re.search(r'\$\w+', cypher) or '_PLACEHOLDER' in cypher:
            raise TemplateMatchError(f"Cypher 含未替换占位符，模板填充失败：{cypher[:200]}")

        # 第三步：执行
        rows = self._execute(cypher)
        return {
            "template_id": extraction.get("template_id", "unknown"),
            "cypher": cypher,
            "params": extraction.get("params", {}),
            "rows": rows,
            "source": "template",
        }

    async def _select_chapters(self, question: str, entity_context: str = "") -> list[str]:
        prefix = f"{entity_context}\n\n" if entity_context else ""
        prompt = f"{prefix}查询库目录：\n{self._index_text}\n\n用户问题：{question}"
        messages = [
            {"role": "system", "content": _SELECT_SYSTEM},
            {"role": "user", "content": prompt},
        ]
        raw = await self.llm.chat(messages)
        try:
            parsed = json.loads(self._strip_json(raw.text))
            return parsed.get("selected", [])
        except Exception:
            return []

    async def _extract_and_fill(self, question: str, chapter_text: str, entity_context: str = "") -> dict:
        prefix = f"{entity_context}\n\n" if entity_context else ""
        prompt = f"{prefix}查询模板文档：\n{chapter_text}\n\n用户问题：{question}"
        messages = [
            {"role": "system", "content": _EXTRACT_SYSTEM},
            {"role": "user", "content": prompt},
        ]
        raw = await self.llm.chat(messages)
        try:
            return json.loads(self._strip_json(raw.text))
        except Exception as e:
            raise TemplateMatchError(f"参数提取解析失败：{e}") from e

    def _execute(self, cypher: str) -> list[dict]:
        try:
            with self._driver.session() as session:
                result = session.run(cypher)
                return [dict(r) for r in result]
        except Exception as e:
            raise TemplateMatchError(f"Cypher 执行失败：{e}") from e

    @staticmethod
    def _strip_json(raw: str) -> str:
        raw = raw.strip()
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
        return m.group(1) if m else raw

    def close(self):
        self._driver.close()
