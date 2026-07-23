"""
银层扩展检索器。

职责：
  1. 启动时加载 query_library/silver_extensions/*.md
  2. 从 KG 查询结果检测实体类型，生成提示文本（第一步：只提示，不查数据）
  3. 从对话历史检测用户是否在请求银层详情（第二步：执行 SQL）
  4. 执行 SQLite 查询并返回结果
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

_EXTENSIONS_DIR = Path(__file__).parent.parent / "query_library" / "silver_extensions"
_PROJECT_ROOT = Path(__file__).parent.parent.parent

# KG 结果字段 → 实体类型
_ENTITY_FIELD_MAP = {
    "adc_id":       "ADC",
    "variation_id": "Variant",
    "nct_id":       "ClinicalTrial",
    "model_id":     "CellLine",
    "protac_id":    "PROTAC",
}

# 实体类型对应的"名称字段"（用于文本匹配类 SQL）
_ENTITY_NAME_FIELD = {
    "ADC": "adc_name",
}

# 触发"全部查询"的关键词
_ALL_KEYWORDS = ["全部", "所有", "完整", "都查", "都要", "详细信息", "全查"]


# 触发描述中的疑问框架词，去除后只剩内容词
_TRIGGER_NOISE = re.compile(
    r'用户问|XX\s*\w*|有哪些|用于哪些|是什么|是否有|如何查|怎么查|'
    r'的是什|么时候|什么时|时间批|么样的'
)


def _extract_topic_keywords(trigger: str) -> list[str]:
    """从触发描述中提取纯内容关键词（去除疑问框架和标点）。"""
    # 提取引号内短语
    phrases = re.findall(r'"([^"]+)"', trigger)
    # 无引号时用整个 trigger
    if not phrases:
        phrases = [trigger]

    keywords: list[str] = []
    for phrase in phrases:
        cleaned = _TRIGGER_NOISE.sub(" ", phrase)
        # 按非中文非英文字符拆分
        for part in re.split(r'[^\u4e00-\u9fffa-zA-Z0-9]+', cleaned):
            part = part.strip()
            if len(part) >= 2:
                keywords.append(part)
    return keywords


@dataclass
class SilverGroup:
    name: str
    trigger: str            # 触发条件描述（用于展示给用户）
    sql: str                # 含 ? 占位符的 SQL
    topic_keywords: list[str] = field(default_factory=list)  # 预计算的内容关键词
    use_name: bool = False  # True 时 ? 替换为实体名称而非链接键值
    note: str = ""


@dataclass
class SilverExtension:
    entity_type: str
    link_key: str      # KG 链接键字段名（如 adc_id）
    db_path: Path
    groups: list[SilverGroup] = field(default_factory=list)


class SilverRetriever:

    def __init__(self):
        self._extensions: dict[str, SilverExtension] = {}
        self._load_all()

    # ── 加载 ────────────────────────────────────────────────────────

    def _load_all(self):
        if not _EXTENSIONS_DIR.exists():
            return
        for md in sorted(_EXTENSIONS_DIR.glob("*.md")):
            ext = self._parse_extension(md)
            if ext:
                self._extensions[ext.entity_type] = ext

    def _parse_extension(self, path: Path) -> SilverExtension | None:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()

        entity_type = path.stem
        link_key = ""
        db_file = ""

        for line in lines[:10]:
            if "KG链接键:" in line:
                link_key = line.split(":", 1)[1].strip().split("（")[0].split()[0]
            elif "银层文件:" in line:
                db_file = line.split(":", 1)[1].strip()

        if not link_key or not db_file:
            return None

        db_path = _PROJECT_ROOT / db_file

        groups = self._parse_groups(lines)
        return SilverExtension(
            entity_type=entity_type,
            link_key=link_key,
            db_path=db_path,
            groups=groups,
        )

    def _parse_groups(self, lines: list[str]) -> list[SilverGroup]:
        groups = []
        i = 0
        while i < len(lines):
            if lines[i].startswith("GROUP "):
                # GROUP 名称 → db文件
                header = lines[i]
                m = re.match(r"GROUP (.+?)\s+→", header)
                name = m.group(1).strip() if m else header[6:].split("→")[0].strip()

                trigger, note, sql_lines, use_name = "", "", [], False
                in_sql = False
                j = i + 1
                while j < len(lines):
                    line = lines[j]
                    if line.startswith("GROUP ") or line.startswith("---") or line.startswith("## "):
                        break
                    stripped = line.strip()
                    if stripped.startswith("触发:"):
                        trigger = stripped.split("触发:", 1)[1].strip()
                    elif stripped.startswith("⚠️"):
                        note = stripped
                    elif stripped == "SQL:":
                        in_sql = True
                    elif in_sql and line.startswith("    "):
                        sql_lines.append(line.strip())
                    elif in_sql and not line.startswith("    ") and stripped:
                        in_sql = False
                    # 检测是否需要用名称而非 ID
                    if "adc_name" in line or "参数传入" in line and "adc_name" in line:
                        use_name = True
                    j += 1

                sql = "\n".join(sql_lines).strip()
                if sql:
                    groups.append(SilverGroup(
                        name=name, trigger=trigger, sql=sql,
                        topic_keywords=_extract_topic_keywords(trigger),
                        use_name=use_name, note=note,
                    ))
                i = j
            else:
                i += 1
        return groups

    # ── 第一步：检测实体，生成提示 ─────────────────────────────────

    def get_hint(self, rows: list[dict]) -> str | None:
        """
        从 KG 查询结果提取实体类型和 ID，生成提示文本。
        返回 None 表示无匹配的银层扩展。
        """
        detected = self._detect_entity(rows)
        if not detected:
            return None
        entity_type, link_value, name_value = detected
        ext = self._extensions.get(entity_type)
        if not ext or not ext.groups:
            return None

        group_lines = "\n".join(
            f"  • **{g.name}**：{g.trigger}" for g in ext.groups
            if "不可查" not in g.name
        )
        # 在提示中嵌入机器可读的实体标记，供第二步解析
        entity_tag = f"{entity_type}:{link_value}"
        if name_value:
            entity_tag += f"|{name_value}"

        return (
            f"\n\n---\n"
            f"💡 **银层中还有可查询的详细数据**（`{entity_tag}`）：\n"
            f"{group_lines}\n\n"
            f"需要查询哪项详细信息？直接告知即可。"
        )

    def _detect_entity(self, rows: list[dict]) -> tuple[str, str, str] | None:
        """返回 (entity_type, link_key_value, name_value) 或 None。"""
        if not rows:
            return None
        first = rows[0]
        for field_name, entity_type in _ENTITY_FIELD_MAP.items():
            if field_name in first and first[field_name]:
                link_value = str(first[field_name])
                # 尝试获取名称字段（用于文本匹配）
                name_field = _ENTITY_NAME_FIELD.get(entity_type, "")
                name_value = str(first.get(name_field, "")) if name_field else ""
                return entity_type, link_value, name_value
        return None

    # ── 第二步：检测用户是否请求银层详情 ─────────────────────────

    def detect_silver_request(
        self,
        question: str,
        history: list[dict] | None,
    ) -> tuple[str, str, str, list[SilverGroup]] | None:
        """
        从对话历史中找上一轮的银层提示，匹配用户当前问题。

        返回 (entity_type, link_value, name_value, matched_groups) 或 None。
        matched_groups 为单个 GROUP 或全部 GROUPs（用户问"全部"时）。
        """
        if not history:
            return None

        # 从最近的 assistant 消息中找银层提示标记
        entity_type = link_value = name_value = None
        for msg in reversed(history):
            if msg.get("role") != "assistant":
                continue
            content = msg.get("content", "")
            # content 在新版 Gradio 中可能是 list（多模态块格式），需转为纯文本
            if isinstance(content, list):
                content = " ".join(
                    p.get("text", "") if isinstance(p, dict) else str(p)
                    for p in content
                ).strip()
            if not isinstance(content, str):
                content = str(content)
            m = re.search(r"`(\w+):([^\s|`]+)(?:\|([^`]+))?`", content)
            if m and "银层中还有可查询" in content:
                entity_type = m.group(1)
                link_value = m.group(2)
                name_value = m.group(3) or ""
                break

        if not entity_type:
            return None

        ext = self._extensions.get(entity_type)
        if not ext:
            return None

        # 用户说"全部/所有/完整"→ 返回全部 GROUP
        if any(kw in question for kw in _ALL_KEYWORDS):
            return entity_type, link_value, name_value, ext.groups

        # 按 GROUP 预计算的内容关键词匹配
        # 用户问题同样提取2-3字中文滑动窗口子串 + 3字以上英文词
        q_tokens: set[str] = set()
        for run in re.findall(r'[\u4e00-\u9fff]+', question):
            for n in (2, 3):
                for i in range(len(run) - n + 1):
                    q_tokens.add(run[i:i + n])
        q_tokens.update(w.lower() for w in re.findall(r'[a-zA-Z]{3,}', question))

        matched = []
        for group in ext.groups:
            kw_lower = [k.lower() for k in group.topic_keywords]
            if any(tok.lower() in kw for kw in kw_lower for tok in q_tokens
                   if len(tok) >= 2):
                matched.append(group)

        if matched:
            return entity_type, link_value, name_value, matched

        # 用户直接说 GROUP 名称（如"适应症"、"临床试验"）
        for group in ext.groups:
            if group.name in question:
                return entity_type, link_value, name_value, [group]

        return None

    # ── 执行 SQL ───────────────────────────────────────────────────

    def execute_groups(
        self,
        entity_type: str,
        link_value: str,
        name_value: str,
        groups: list[SilverGroup],
    ) -> dict[str, list[dict]]:
        """
        执行指定 GROUP 列表的 SQL，返回 {group_name: rows}。
        """
        ext = self._extensions.get(entity_type)
        if not ext or not ext.db_path.exists():
            return {}

        results = {}
        for group in groups:
            # use_name=True 的 GROUP 用实体名称替换 ?（如 ADC 抗体文本匹配）
            param_value = name_value if group.use_name and name_value else link_value
            rows = self._run_sql(ext.db_path, group.sql, param_value)
            results[group.name] = rows

        return results

    @staticmethod
    def _run_sql(db_path: Path, sql: str, param_value: str) -> list[dict]:
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            param_count = sql.count("?")
            cur.execute(sql, tuple([param_value] * param_count))
            rows = [dict(r) for r in cur.fetchall()]
            conn.close()
            return rows
        except Exception as e:
            return [{"_error": str(e)}]
