"""
对话主界面：查询 + 历史记录 + 导出。
"""
from __future__ import annotations

import asyncio

import gradio as gr

from app.db import User, get_user_logs
from app.engine.engine import QueryEngine, STRATEGIES
from app.export.exporter import export

# LLM 提供商选项
LLM_CHOICES = ["deepseek", "qwen", "claude", "openai"]
STRATEGY_LABELS = {
    "auto":     "🤖 自动（推荐）",
    "template": "📋 模板查询",
    "graph":    "🕸 图遍历",
    "cypher":   "⚡ Cypher生成",
    "vector":   "🔍 纯向量",
}
EXPORT_FORMATS = ["CSV", "Excel", "JSON", "Word", "Markdown"]


def build_chat_ui(user: User, engine: QueryEngine):
    """返回对话主界面 Block。"""

    # 保存最近一次查询结果供导出使用
    last_result = {"data": None}

    with gr.Blocks() as chat_block:

        gr.Markdown(f"### 👤 {user.username}{'（管理员）' if user.is_admin else ''}")

        with gr.Row():
            # ── 左侧设置面板 ──────────────────────────────────────
            with gr.Column(scale=1, min_width=200):
                gr.Markdown("#### ⚙ 设置")
                llm_radio = gr.Radio(
                    choices=LLM_CHOICES,
                    value=LLM_CHOICES[0],
                    label="LLM 提供商",
                )
                strategy_radio = gr.Radio(
                    choices=list(STRATEGY_LABELS.keys()),
                    value="auto",
                    label="查询策略",
                )
                gr.Markdown("---")
                gr.Markdown("#### 📥 导出结果")
                export_fmt = gr.Dropdown(
                    choices=EXPORT_FORMATS,
                    value="CSV",
                    label="格式",
                )
                export_btn = gr.Button("下载", variant="secondary")
                export_file = gr.File(label="", visible=False)

            # ── 右侧对话区 ────────────────────────────────────────
            with gr.Column(scale=4):
                chatbot = gr.Chatbot(
                    label="对话",
                    height=480,
                )
                with gr.Row():
                    question_input = gr.Textbox(
                        placeholder="输入问题，如：EGFR靶点有哪些已上市药物？",
                        label="",
                        scale=5,
                        show_label=False,
                    )
                    send_btn = gr.Button("发送", variant="primary", scale=1)

                source_md = gr.Markdown("", elem_id="source_info")
                token_md = gr.Markdown("")

        # ── 查询历史 Tab ──────────────────────────────────────────
        with gr.Accordion("📜 我的查询历史", open=False):
            history_table = gr.Dataframe(
                headers=["时间", "问题", "策略", "LLM", "Token消耗", "耗时(ms)"],
                datatype=["str", "str", "str", "str", "number", "number"],
                label="",
            )
            refresh_btn = gr.Button("刷新", size="sm")

            def load_history():
                logs = get_user_logs(user.id, limit=50)
                rows = [
                    [
                        log["created_at"],
                        log["question"][:60] + ("..." if len(log["question"]) > 60 else ""),
                        log["strategy"],
                        log["llm_provider"],
                        log["tokens_in"] + log["tokens_out"],
                        log["duration_ms"],
                    ]
                    for log in logs
                ]
                return rows

            refresh_btn.click(load_history, outputs=[history_table])

        # ── 事件处理 ──────────────────────────────────────────────

        def do_query(question, history, strategy, llm_provider):
            if not question.strip():
                return history, "", "", ""

            history = history or []
            history.append((question, "⏳ 查询中..."))
            yield history, "", "", ""

            try:
                # 切换 LLM（如果和当前不同）
                if engine._llm_name != llm_provider:
                    from app.config import get_llm_config
                    from app.llm import create_llm
                    cfg = get_llm_config(llm_provider)
                    engine._llm = create_llm(
                        provider=cfg["provider"],
                        api_key=cfg["api_key"],
                        model=cfg.get("model"),
                    )
                    engine._llm_name = llm_provider
                    engine._template.llm = engine._llm
                    engine._cypher.llm = engine._llm

                result = asyncio.get_event_loop().run_until_complete(
                    engine.query(question, strategy=strategy, user_id=user.id)
                )
                last_result["data"] = result

                history[-1] = (question, result.answer)
                source = f"📌 **来源**：{result.source_detail}"
                tokens = (f"🔢 Token：输入 {result.tokens_in} / 输出 {result.tokens_out} "
                          f"| ⏱ {result.duration_ms} ms")

            except Exception as e:
                history[-1] = (question, f"❌ 查询失败：{e}")
                source, tokens = "", ""

            yield history, source, tokens, ""

        send_btn.click(
            do_query,
            inputs=[question_input, chatbot, strategy_radio, llm_radio],
            outputs=[chatbot, source_md, token_md, question_input],
        )
        question_input.submit(
            do_query,
            inputs=[question_input, chatbot, strategy_radio, llm_radio],
            outputs=[chatbot, source_md, token_md, question_input],
        )

        def do_export(fmt):
            if last_result["data"] is None:
                return gr.update(visible=False)
            path = export(last_result["data"], fmt.lower())
            return gr.update(value=path, visible=True)

        export_btn.click(do_export, inputs=[export_fmt], outputs=[export_file])

    return chat_block
