"""
QueryEngine：主查询引擎。

支持 5 种策略模式：
  auto     → C → A → B 三层降级
  template → 强制策略 C（模板）
  graph    → 强制策略 A（向量+图遍历）
  cypher   → 强制策略 B（LLM生成Cypher）
  vector   → 纯向量检索

改进：
  - 多轮对话记忆：将最近 N 轮历史注入 LLM
  - 大数据集分级处理：>DATA_SAMPLE_THRESHOLD 条时只给 LLM 统计摘要+样本，
    完整数据自动保存为 CSV 文件供下载
"""
from __future__ import annotations

import csv
import logging
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from sentence_transformers import SentenceTransformer

from app.config import get_config, get_llm_config
from app.llm import create_llm, BaseLLMProvider
from app.retriever.vector import VectorRetriever, VectorHit
from app.retriever.graph import GraphRetriever
from app.retriever.cypher import CypherRetriever, CypherGenerationError
from app.retriever.silver import SilverRetriever
from app.engine.template import TemplateEngine, TemplateMatchError

log = logging.getLogger(__name__)

STRATEGIES = ("auto", "template", "graph", "cypher", "vector")

# 超过此条数时不全量给 LLM，改为统计摘要 + 样本
DATA_SAMPLE_THRESHOLD = 20
# 传给 LLM 的样本条数
DATA_SAMPLE_SIZE = 10
# 对话历史传给 LLM 的最大消息数（1轮=2条）
HISTORY_WINDOW = 10

_ANSWER_SYSTEM = """你是 PharmaBrain 药学知识助手。根据检索到的知识图谱数据，用中文回答用户问题。

要求：
- 直接回答问题，数据来源已由系统提供
- 如果数据不足，明确说明"数据库中暂无相关记录"
- 回答要简洁、专业，适当使用列表和表格
- 【严格禁止】不得使用任何来自训练知识的药物名称、化合物名称或数据，所有信息必须来自检索结果
- 【禁止省略记录】必须展示所有检索到的记录，不得以"无关"为由丢弃任何条目；若某条记录可能不符合用户查询意图，可在其后加备注说明，但不得省略
- 数据中只有 chembl_id 时，直接展示 chembl_id，不要推断或补充药物商品名
- 如果检索结果为统计摘要（含"共N条记录"字样），基于统计数据回答即可
"""


@dataclass
class QueryResult:
    question: str
    answer: str
    strategy_used: str
    source_detail: str
    raw_data: list[dict] = field(default_factory=list)
    llm_provider: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    duration_ms: int = 0
    data_file: str | None = None   # 完整数据 CSV 路径（大数据集时自动生成）


class QueryEngine:

    def __init__(
        self,
        model: SentenceTransformer | None = None,
        llm_provider: str | None = None,
    ):
        cfg = get_config()
        self._model = model or SentenceTransformer(
            str(__import__("pathlib").Path(__file__).parent.parent.parent
                / "gold/vector/models/bge-m3")
        )
        llm_cfg = get_llm_config(llm_provider)
        self._llm: BaseLLMProvider = create_llm(
            provider=llm_cfg["provider"],
            api_key=llm_cfg["api_key"],
            model=llm_cfg.get("model"),
        )
        self._llm_name = llm_cfg["provider"]

        self._vector = VectorRetriever(model=self._model)
        self._graph = GraphRetriever()
        self._cypher = CypherRetriever(llm=self._llm)
        self._template = TemplateEngine(llm=self._llm)
        self._silver = SilverRetriever()

    async def query(
        self,
        question: str,
        strategy: str = "auto",
        user_id: int | None = None,
        chat_history: list[dict] | None = None,
        session_ctx=None,               # SessionContext | None
    ) -> QueryResult:
        """
        chat_history: Gradio Chatbot 历史（messages 格式），用于多轮上下文。
                      调用方应传入当前问题之前的历史，不含本轮占位消息。
        session_ctx:  SessionContext，用于指代消解和实体背景注入。
        """
        strategy = strategy.lower()
        if strategy not in STRATEGIES:
            raise ValueError(f"不支持的策略：{strategy!r}，可选：{STRATEGIES}")

        t0 = time.monotonic()

        # ── Step 0：指代消解 ──────────────────────────────────────
        resolved_question = question
        if session_ctx is not None:
            from app.memory.resolver import resolve
            resolved_question = await resolve(question, session_ctx, self._llm)

        entity_context = session_ctx.to_context_text() if session_ctx else ""

        if strategy == "auto":
            result = await self._auto(resolved_question, chat_history, entity_context)
        elif strategy == "template":
            result = await self._run_template(resolved_question, chat_history, strict=True, entity_context=entity_context)
        elif strategy == "graph":
            result = await self._run_graph(resolved_question, chat_history)
        elif strategy == "cypher":
            result = await self._run_cypher(resolved_question, chat_history, entity_context)
        else:
            result = await self._run_vector(resolved_question, chat_history)

        # 原始问题保留在 result 中（指代消解后的问题仅用于查询，不展示）
        result.question = question

        result.duration_ms = int((time.monotonic() - t0) * 1000)

        # ── 更新 session_ctx ──────────────────────────────────────
        if session_ctx is not None:
            from app.memory.extractor import update_from_query
            update_from_query(
                ctx=session_ctx,
                question=question,
                strategy_used=result.strategy_used,
                raw_data=result.raw_data,
                template_params=getattr(result, "_template_params", None),
            )

        if user_id is not None:
            try:
                from app.db import log_query
                log_query(
                    user_id=user_id,
                    question=question,
                    strategy=result.strategy_used,
                    llm_provider=result.llm_provider,
                    tokens_in=result.tokens_in,
                    tokens_out=result.tokens_out,
                    duration_ms=result.duration_ms,
                    result_count=len(result.raw_data),
                )
            except Exception as e:
                log.warning(f"写查询日志失败：{e}")

        return result

    # ── 自动路由 ───────────────────────────────────────────────────

    async def _auto(self, question: str, history: list[dict] | None, entity_context: str = "") -> QueryResult:
        # 前置检测：用户是否在请求上一轮提示的银层详情
        silver_req = self._silver.detect_silver_request(question, history)
        if silver_req:
            return await self._run_silver(question, silver_req, history)

        # 第一层：模板（C）
        try:
            result = await self._run_template(question, history, strict=False, entity_context=entity_context)
            if result.raw_data:
                return self._append_silver_hint(result)
            log.info("策略C返回空结果，降级到策略B")
        except TemplateMatchError as e:
            log.info(f"策略C未命中，降级到策略B：{e}")

        # 第二层：Cypher 生成（B）
        try:
            result = await self._run_cypher(question, history, entity_context)
            if result.raw_data:
                return self._append_silver_hint(result)
            log.info("策略B返回空结果，降级到策略A")
        except CypherGenerationError as e:
            log.warning(f"策略B失败，降级到策略A：{e}")

        # 第三层：图遍历（A）
        result = await self._run_graph(question, history)
        if result.raw_data:
            return self._append_silver_hint(result)
        log.info("策略A无结果，降级到向量")

        return await self._run_vector(question, history)

    # ── 各策略实现 ─────────────────────────────────────────────────

    async def _run_template(self, question: str, history, strict: bool, entity_context: str = "") -> QueryResult:
        result = await self._template.query(question, entity_context=entity_context)
        answer, ti, to, data_file = await self._generate_answer(
            question, result["rows"], history=history
        )
        qr = QueryResult(
            question=question, answer=answer,
            strategy_used="template", source_detail=f"模板 {result['template_id']}",
            raw_data=result["rows"], llm_provider=self._llm_name,
            tokens_in=ti, tokens_out=to, data_file=data_file,
        )
        qr._template_params = result.get("params", {})
        return qr

    async def _run_graph(self, question: str, history) -> QueryResult:
        hits = self._vector.search(question, top_k=3)
        if not hits:
            return QueryResult(
                question=question, answer="向量检索无结果",
                strategy_used="graph", source_detail="", llm_provider=self._llm_name,
            )

        best = hits[0]
        label = self._collection_to_label(best.collection)
        graph_results = self._graph.expand(best.id, label)
        rows, paths_used = [], []
        for gr in graph_results:
            for n in gr.neighbors:
                row = {"_node_type": n.label, **n.props}
                rows.append(row)
            paths_used.append(gr.path_name)

        answer, ti, to, data_file = await self._generate_answer(
            question, rows, context_hits=hits[:3], history=history
        )
        return QueryResult(
            question=question, answer=answer, strategy_used="graph",
            source_detail=f"向量命中 {best.collection}:{best.id}，图路径：{', '.join(paths_used) or '无'}",
            raw_data=rows, llm_provider=self._llm_name,
            tokens_in=ti, tokens_out=to, data_file=data_file,
        )

    async def _run_cypher(self, question: str, history, entity_context: str = "") -> QueryResult:
        result = await self._cypher.query(question, entity_context=entity_context)
        answer, ti, to, data_file = await self._generate_answer(
            question, result["rows"], history=history
        )
        return QueryResult(
            question=question, answer=answer, strategy_used="cypher",
            source_detail=f"Cypher: {result['cypher'][:120]}...",
            raw_data=result["rows"], llm_provider=self._llm_name,
            tokens_in=ti, tokens_out=to, data_file=data_file,
        )

    async def _run_vector(self, question: str, history) -> QueryResult:
        hits = self._vector.search(question, top_k=10)
        rows = [{"collection": h.collection, "score": h.score, **h.payload} for h in hits]
        answer, ti, to, data_file = await self._generate_answer(
            question, rows, history=history
        )
        cols = list({h.collection for h in hits})
        return QueryResult(
            question=question, answer=answer, strategy_used="vector",
            source_detail=f"向量检索集合：{', '.join(cols)}",
            raw_data=rows, llm_provider=self._llm_name,
            tokens_in=ti, tokens_out=to, data_file=data_file,
        )

    # ── 银层扩展 ────────────────────────────────────────────────────

    def _append_silver_hint(self, result: QueryResult) -> QueryResult:
        """KG 查询结果有数据时，尝试追加银层提示。"""
        hint = self._silver.get_hint(result.raw_data)
        if hint:
            result.answer += hint
        return result

    async def _run_silver(
        self,
        question: str,
        silver_req: tuple,
        history: list[dict] | None,
    ) -> QueryResult:
        """执行银层 SQL 查询，返回结果。"""
        entity_type, link_value, name_value, groups = silver_req

        all_rows_by_group = self._silver.execute_groups(
            entity_type, link_value, name_value, groups
        )

        # 把各 GROUP 结果拼成带分组标题的文本，再统一交给 LLM 生成回答
        rows_flat: list[dict] = []
        context_parts: list[str] = []
        for group_name, rows in all_rows_by_group.items():
            if rows and "_error" not in rows[0]:
                context_parts.append(f"【{group_name}】共 {len(rows)} 条")
                rows_flat.extend(rows)
            else:
                err = rows[0].get("_error", "无数据") if rows else "无数据"
                context_parts.append(f"【{group_name}】{err}")

        group_summary = "、".join(context_parts)
        source_detail = f"银层 {entity_type}（{link_value}）：{group_summary}"

        answer, ti, to, data_file = await self._generate_answer(
            question, rows_flat, history=history
        )
        return QueryResult(
            question=question, answer=answer,
            strategy_used="silver",
            source_detail=source_detail,
            raw_data=rows_flat, llm_provider=self._llm_name,
            tokens_in=ti, tokens_out=to, data_file=data_file,
        )

    # ── 核心：生成回答 ─────────────────────────────────────────────

    async def _generate_answer(
        self,
        question: str,
        rows: list[dict],
        context_hits: list[VectorHit] | None = None,
        history: list[dict] | None = None,
    ) -> tuple[str, int, int, str | None]:
        """返回 (answer_text, tokens_in, tokens_out, data_file_path_or_None)。"""

        data_text, data_file = self._prepare_data_context(rows, context_hits, question)

        # 构建消息：system + 历史（最近 HISTORY_WINDOW 条）+ 当前问题
        messages: list[dict] = [{"role": "system", "content": _ANSWER_SYSTEM}]
        if history:
            # 只取最近几轮，content 统一转为字符串，截断过长内容（只保留对话部分）
            MAX_CONTENT = 400  # 每条历史消息最多保留字符数
            recent = []
            for m in history[-HISTORY_WINDOW:]:
                content = m.get("content", "")
                if isinstance(content, list):
                    content = " ".join(
                        p.get("text", "") if isinstance(p, dict) else str(p)
                        for p in content
                    ).strip()
                if not content or content.startswith("⏳"):
                    continue
                if len(content) > MAX_CONTENT:
                    content = content[:MAX_CONTENT] + "…"
                recent.append({"role": m["role"], "content": content})
            messages.extend(recent)

        messages.append({
            "role": "user",
            "content": f"问题：{question}\n\n检索数据：\n{data_text}",
        })

        resp = await self._llm.chat(messages)
        return resp.text, resp.tokens_in, resp.tokens_out, data_file

    # ── 数据上下文准备 ─────────────────────────────────────────────

    @staticmethod
    def _prepare_data_context(
        rows: list[dict],
        context_hits: list[VectorHit] | None = None,
        question: str = "",
    ) -> tuple[str, str | None]:
        """
        返回 (给 LLM 的数据文本, 完整数据 CSV 路径或 None)。

        - rows ≤ DATA_SAMPLE_THRESHOLD：全量文本，不生成文件
        - rows > DATA_SAMPLE_THRESHOLD：统计摘要 + 样本文本 + 生成 CSV
        """
        hits_prefix = ""
        if context_hits:
            hits_prefix = "向量检索命中节点：\n" + "\n".join(
                f"- [{h.collection}] {h.payload.get('_id', '')} (相似度 {h.score:.3f})"
                for h in context_hits
            ) + "\n\n关联数据：\n"

        if not rows:
            return hits_prefix + "（无数据）", None

        data_file = QueryEngine._save_csv(rows, question)

        if len(rows) <= DATA_SAMPLE_THRESHOLD:
            text = hits_prefix + QueryEngine._rows_to_text(rows)
            return text, data_file

        # 大数据集：摘要 + 样本
        summary = QueryEngine._build_summary(rows)
        sample_text = QueryEngine._rows_to_text(rows[:DATA_SAMPLE_SIZE])

        text = (
            hits_prefix
            + summary
            + f"\n\n【数据样本（前 {DATA_SAMPLE_SIZE} 条）】\n"
            + sample_text
            + f"\n\n（完整 {len(rows)} 条数据已保存为 CSV 文件供下载）"
        )
        return text, data_file

    @staticmethod
    def _rows_to_text(rows: list[dict]) -> str:
        lines = []
        for i, row in enumerate(rows, 1):
            parts = ", ".join(f"{k}={v}" for k, v in row.items() if v is not None)
            lines.append(f"{i}. {parts}")
        return "\n".join(lines)

    @staticmethod
    def _build_summary(rows: list[dict]) -> str:
        total = len(rows)
        lines = [f"【检索结果统计】共 {total} 条记录"]

        # 收集各字段值
        numeric: dict[str, list[float]] = {}
        categorical: dict[str, list[str]] = {}
        for row in rows:
            for k, v in row.items():
                if isinstance(v, (int, float)) and v is not None:
                    numeric.setdefault(k, []).append(float(v))
                elif isinstance(v, str) and v:
                    categorical.setdefault(k, []).append(v)

        if numeric:
            lines.append("\n【数值字段统计】")
            for field_name, vals in numeric.items():
                valid = [v for v in vals if v is not None]
                if not valid:
                    continue
                lines.append(
                    f"  {field_name}: 最小={min(valid):.4g}, 最大={max(valid):.4g}, "
                    f"均值={sum(valid)/len(valid):.4g}, 有效={len(valid)}/{total}"
                )

        if categorical:
            lines.append("\n【分类字段统计】")
            for field_name, vals in categorical.items():
                cnt = Counter(vals)
                top5 = cnt.most_common(5)
                top_str = ", ".join(f"{v}({n})" for v, n in top5)
                lines.append(f"  {field_name}: 共 {len(cnt)} 种 | 前5: {top_str}")

        return "\n".join(lines)

    @staticmethod
    def _make_filename(question: str) -> str:
        """从问题文本提取简短文件名（保留中英文字符，去除标点）。"""
        import re as _re
        # 只保留中文、英文字母、数字、空格
        clean = _re.sub(r"[^\w\u4e00-\u9fff ]", "", question).strip()
        # 截断到 20 字，空格换成下划线
        name = clean[:20].replace(" ", "_").strip("_")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"{name}_{ts}" if name else f"pharma_data_{ts}"

    @staticmethod
    def _save_csv(rows: list[dict], question: str = "") -> str:
        """保存到持久化下载目录，并清理超过 24 小时的旧文件。"""
        downloads_dir = (Path(__file__).parent.parent.parent / "data" / "downloads").resolve()
        downloads_dir.mkdir(parents=True, exist_ok=True)

        # 清理超过 24 小时的旧文件
        cutoff = datetime.now() - timedelta(hours=24)
        for old in downloads_dir.glob("*.csv"):
            try:
                if datetime.fromtimestamp(old.stat().st_mtime) < cutoff:
                    old.unlink()
            except Exception:
                pass

        filename = QueryEngine._make_filename(question)
        path = downloads_dir / f"{filename}.csv"
        if rows:
            # 用所有行的字段并集，避免不同行字段不一致导致 DictWriter 崩溃
            all_keys = list(dict.fromkeys(k for row in rows for k in row.keys()))
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=all_keys,
                                        extrasaction="ignore", restval="")
                writer.writeheader()
                writer.writerows(rows)
        return str(path)

    @staticmethod
    def _collection_to_label(collection: str) -> str:
        mapping = {
            "proteins": "Protein",
            "compounds": "Compound",
            "diseases": "Disease",
            "adcs": "ADC",
            "antibodies": "Antibody",
            "clinical_trials": "ClinicalTrial",
            "variants": "Variant",
            "pathways": "Pathway",
            "go_terms": "GOTerm",
            "side_effects": "SideEffect",
        }
        return mapping.get(collection, "Protein")
