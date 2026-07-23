"""
PharmaBrain KnowledgeOS — Gradio 主入口。

启动方式：
  python -m app.ui.app
"""
from __future__ import annotations

import gradio as gr
from sentence_transformers import SentenceTransformer

from app.config import get_config
from app.db import ensure_admin
from app.engine.engine import QueryEngine
from app.memory.session import SessionContext
from app.ui.admin import build_admin_ui
from app.ui.chat import build_chat_ui

# ── 全局初始化 ─────────────────────────────────────────────────────

ensure_admin()          # 确保管理员账号存在

_model: SentenceTransformer | None = None
_engine: QueryEngine | None = None

# 会话级短期记忆存储：key = session_id（str），value = SessionContext
# 每个浏览器 tab 独立，不跨用户共享
_session_store: dict[str, SessionContext] = {}


def _get_engine() -> QueryEngine:
    global _model, _engine
    if _engine is None:
        from pathlib import Path
        model_path = Path(__file__).parent.parent.parent / "gold/vector/models/bge-m3"
        _model = SentenceTransformer(str(model_path))
        _engine = QueryEngine(model=_model)
    return _engine


# ── 构建应用 ───────────────────────────────────────────────────────

def build_app() -> gr.Blocks:
    cfg = get_config()

    with gr.Blocks(title="PharmaBrain KnowledgeOS") as app:

        # 当前登录用户状态
        current_user = gr.State(None)

        # ── 登录/注册页 ───────────────────────────────────────────
        with gr.Column(visible=True) as auth_col:
            gr.Markdown("# 🔬 PharmaBrain KnowledgeOS")
            gr.Markdown("### 药物知识图谱智能查询系统")

            with gr.Tabs():
                with gr.Tab("登录"):
                    login_user_input = gr.Textbox(label="用户名", placeholder="admin")
                    login_pass_input = gr.Textbox(label="密码", type="password")
                    login_btn = gr.Button("登录", variant="primary")
                    login_msg = gr.Markdown("")

                with gr.Tab("注册（需邀请码）"):
                    reg_user_input = gr.Textbox(label="用户名")
                    reg_pass_input = gr.Textbox(label="密码", type="password",
                                                info="至少6位")
                    reg_code_input = gr.Textbox(label="邀请码")
                    reg_btn = gr.Button("注册", variant="primary")
                    reg_msg = gr.Markdown("")

        # ── 主界面（登录后显示）────────────────────────────────────
        with gr.Column(visible=False) as main_col:
            with gr.Row():
                gr.Markdown("# 🔬 PharmaBrain KnowledgeOS")
                logout_btn = gr.Button("退出登录", size="sm", scale=0)

            user_info_md = gr.Markdown("")

            with gr.Tabs() as main_tabs:
                with gr.Tab("💬 查询"):
                    chat_placeholder = gr.Markdown(
                        "*登录后加载查询界面...*", visible=True
                    )

                with gr.Tab("🛡 管理后台", visible=False) as admin_tab:
                    admin_ui = build_admin_ui()

        # ── 查询界面（静态渲染，登录后切换为 visible）────────────────

        with gr.Column(visible=False) as query_col:
            llm_radio = gr.Radio(
                choices=["deepseek", "qwen", "claude", "openai"],
                value="deepseek", label="LLM 提供商",
            )
            strategy_radio = gr.Radio(
                choices=["auto", "template", "graph", "cypher", "vector"],
                value="auto", label="查询策略",
            )
            chatbot = gr.Chatbot(height=420)

            # 大数据集自动生成的下载文件（紧跟 chatbot，便于用户看到）
            download_tip = gr.Markdown("", visible=False)
            export_file = gr.File(label="📥 点击即可下载完整数据", visible=False)

            with gr.Row():
                question_input = gr.Textbox(
                    placeholder="如：HER2靶点有哪些ADC药物？",
                    label="", scale=5, show_label=False,
                )
                send_btn = gr.Button("发送", variant="primary", scale=1)
                report_btn = gr.Button("📄 生成实体报告", variant="secondary", scale=1)

            source_md = gr.Markdown("")
            token_md = gr.Markdown("")

            # ── 报告生成区域 ──────────────────────────────────────────
            report_status = gr.Markdown("", visible=False)
            report_file   = gr.DownloadButton(label="📥 点击下载实体档案报告", visible=False, variant="secondary")

            # ── 反馈区域（回答出来后显示）────────────────────────────
            with gr.Row(visible=False) as feedback_row:
                gr.Markdown("**这个回答有帮助吗？**")
                good_btn = gr.Button("👍 有帮助", size="sm", variant="secondary")
                bad_btn  = gr.Button("👎 没达到预期", size="sm", variant="secondary")
            with gr.Row(visible=False) as feedback_input_row:
                expected_input = gr.Textbox(
                    placeholder="你期待的答案是什么？（可选，直接点提交跳过）",
                    label="", scale=5, show_label=False,
                )
                submit_feedback_btn = gr.Button("提交", size="sm", scale=1)
            feedback_msg = gr.Markdown("", visible=False)

            with gr.Accordion("📜 我的查询历史", open=False):
                history_table = gr.Dataframe(
                    headers=["时间", "问题", "策略", "LLM", "Token", "耗时ms"],
                )
                gr.Button("刷新历史", size="sm").click(
                    lambda uid: _load_history(uid),
                    inputs=[current_user],
                    outputs=[history_table],
                )

        last_result = gr.State(None)
        last_feedback_rating = gr.State(None)  # 'good' | 'bad'
        session_id = gr.State(None)            # 本 tab 的 session key

        # ── 事件：登录 ────────────────────────────────────────────

        def do_login(username, password):
            import uuid
            from app.db import login_user
            result = login_user(username.strip(), password)
            if isinstance(result, str):
                return (
                    gr.update(value=f"❌ {result}"),
                    None,
                    None,                      # session_id
                    gr.update(visible=True),   # auth_col
                    gr.update(visible=False),  # main_col
                    gr.update(value=""),
                    gr.update(visible=False),  # admin_tab
                    gr.update(visible=False),  # query_col
                )
            sid = str(uuid.uuid4())
            _session_store[sid] = SessionContext(sid)
            return (
                gr.update(value=""),
                result,
                sid,                           # session_id
                gr.update(visible=False),  # auth_col
                gr.update(visible=True),   # main_col
                gr.update(value=f"👤 **{result.username}**{'（管理员）' if result.is_admin else ''}"),
                gr.update(visible=result.is_admin),  # admin_tab
                gr.update(visible=True),   # query_col
            )

        _login_outputs = [login_msg, current_user, session_id, auth_col, main_col,
                          user_info_md, admin_tab, query_col]
        login_btn.click(do_login, inputs=[login_user_input, login_pass_input], outputs=_login_outputs)
        login_user_input.submit(do_login, inputs=[login_user_input, login_pass_input], outputs=_login_outputs)

        # ── 事件：注册 ────────────────────────────────────────────

        def do_register(username, password, code):
            from app.db import register_user
            if not username.strip():
                return gr.update(value="❌ 用户名不能为空")
            if len(password) < 6:
                return gr.update(value="❌ 密码至少6位")
            result = register_user(username.strip(), password, code.strip())
            if isinstance(result, str):
                return gr.update(value=f"❌ {result}")
            return gr.update(value="✅ 注册成功，请切换到登录页")

        reg_btn.click(
            do_register,
            inputs=[reg_user_input, reg_pass_input, reg_code_input],
            outputs=[reg_msg],
        )

        # ── 事件：退出 ────────────────────────────────────────────

        def do_logout(sid):
            if sid and sid in _session_store:
                del _session_store[sid]
            return (
                None,
                None,                      # session_id 清空
                gr.update(visible=True),
                gr.update(visible=False),
                gr.update(value=""),
                gr.update(visible=False),  # query_col
            )

        logout_btn.click(
            do_logout,
            inputs=[session_id],
            outputs=[current_user, session_id, auth_col, main_col, user_info_md, query_col],
        )

        _hidden = (gr.update(visible=False),) * 3   # feedback_row, feedback_input_row, feedback_msg

        def do_query(question, history, strategy, llm_provider, user, sid):
            if not question.strip() or user is None:
                yield (history, "", "", question, None,
                       gr.update(visible=False), gr.update(visible=False)) + _hidden
                return

            history = history or []
            prev_history = list(history)

            history.append({"role": "user", "content": question})
            history.append({"role": "assistant", "content": "⏳ 查询中..."})
            yield (history, "", "", "", None,
                   gr.update(visible=False), gr.update(visible=False)) + _hidden

            try:
                engine = _get_engine()
                if engine._llm_name != llm_provider:
                    from app.config import get_llm_config
                    from app.llm import create_llm
                    llm_cfg = get_llm_config(llm_provider)
                    engine._llm = create_llm(
                        provider=llm_cfg["provider"],
                        api_key=llm_cfg["api_key"],
                        model=llm_cfg.get("model"),
                    )
                    engine._llm_name = llm_provider
                    engine._template.llm = engine._llm
                    engine._cypher.llm = engine._llm

                ctx = _session_store.get(sid) if sid else None

                import asyncio

                async def _query_with_timeout():
                    return await asyncio.wait_for(
                        engine.query(
                            question,
                            strategy=strategy,
                            user_id=user.id,
                            chat_history=prev_history,
                            session_ctx=ctx,
                        ),
                        timeout=120,  # 最长等待 120 秒
                    )

                result = asyncio.run(_query_with_timeout())
                history[-1] = {"role": "assistant", "content": result.answer}
                source = f"📌 **来源**：{result.source_detail}"
                tokens = (f"🔢 Token：输入 {result.tokens_in} / 输出 {result.tokens_out}"
                          f" | ⏱ {result.duration_ms} ms")

                # 大数据集自动显示下载文件
                if result.data_file:
                    n = len(result.raw_data)
                    file_update = gr.update(value=result.data_file, visible=True)
                    tip_update = gr.update(
                        value=f"**共 {n} 条记录** — 点击下方文件名下载完整 CSV",
                        visible=True,
                    )
                    tokens += f" | 📊 {n} 条"
                else:
                    file_update = gr.update(visible=False)
                    tip_update = gr.update(visible=False)

                yield (history, source, tokens, "", result, file_update, tip_update,
                       gr.update(visible=True), gr.update(visible=False),
                       gr.update(visible=False))

            except asyncio.TimeoutError:
                history[-1] = {"role": "assistant", "content": "⏱ 查询超时（>120秒），请尝试换一种问法或切换策略"}
                yield (history, "", "", "", None,
                       gr.update(visible=False), gr.update(visible=False)) + _hidden
            except Exception as e:
                history[-1] = {"role": "assistant", "content": f"❌ 查询失败：{str(e)}"}
                yield (history, "", "", "", None,
                       gr.update(visible=False), gr.update(visible=False)) + _hidden

        _query_outputs = [chatbot, source_md, token_md, question_input, last_result,
                          export_file, download_tip,
                          feedback_row, feedback_input_row, feedback_msg]

        send_btn.click(do_query,
            inputs=[question_input, chatbot, strategy_radio, llm_radio, current_user, session_id],
            outputs=_query_outputs)
        question_input.submit(do_query,
            inputs=[question_input, chatbot, strategy_radio, llm_radio, current_user, session_id],
            outputs=_query_outputs)

        # ── 事件：生成实体报告 ─────────────────────────────────────

        async def do_report(question, llm_provider, user, sid):
            if user is None:
                yield gr.update(value="请先登录", visible=True), gr.update(visible=False)
                return

            ctx = _session_store.get(sid) if sid else None

            # 输入框为空时，尝试从会话记忆中取最近实体
            effective_question = question.strip()
            if not effective_question:
                if ctx:
                    last = ctx.get_latest_entity()
                    if last:
                        effective_question = last.name
                if not effective_question:
                    yield gr.update(value="请在输入框中输入实体名称", visible=True), gr.update(visible=False)
                    return

            yield gr.update(value="⏳ 正在识别实体并生成报告，请稍候...", visible=True), gr.update(visible=False)

            try:
                engine = _get_engine()
                if engine._llm_name != llm_provider:
                    from app.config import get_llm_config
                    from app.llm import create_llm
                    llm_cfg = get_llm_config(llm_provider)
                    engine._llm = create_llm(
                        provider=llm_cfg["provider"],
                        api_key=llm_cfg["api_key"],
                        model=llm_cfg.get("model"),
                    )
                    engine._llm_name = llm_provider
                    engine._template.llm = engine._llm
                    engine._cypher.llm   = engine._llm

                from app.engine.report import ReportEngine
                report_engine = ReportEngine(llm=engine._llm, vector=engine._vector)

                result = await report_engine.generate(effective_question, session_ctx=ctx)

                if result.error:
                    yield gr.update(value=f"❌ {result.error}", visible=True), gr.update(visible=False)
                else:
                    n = len(result.entities)
                    names = "、".join(er.name for er in result.entities)
                    status = (
                        f"✅ 报告生成完成 | 识别到 {n} 个实体：{names}"
                        f" | 耗时 {result.duration_ms} ms"
                    )
                    yield gr.update(value=status, visible=True), gr.update(value=result.word_path, visible=True)

            except Exception as e:
                yield gr.update(value=f"❌ 报告生成失败：{e}", visible=True), gr.update(visible=False)

        report_btn.click(
            do_report,
            inputs=[question_input, llm_radio, current_user, session_id],
            outputs=[report_status, report_file],
        )

        # ── 事件：反馈 ────────────────────────────────────────────

        def do_rate(rating, result, user):
            """点击 👍 或 👎，记录评分，👎 时展开期待输入框。"""
            if result is None or user is None:
                return rating, gr.update(), gr.update(visible=False)
            if rating == "good":
                from app.db import save_feedback
                save_feedback(user.id, result.question,
                              result.answer, result.strategy_used, "good")
                return rating, gr.update(visible=False), gr.update(value="✅ 感谢反馈！", visible=True)
            else:
                return rating, gr.update(visible=True), gr.update(visible=False)

        good_btn.click(
            lambda r, u: do_rate("good", r, u),
            inputs=[last_result, current_user],
            outputs=[last_feedback_rating, feedback_input_row, feedback_msg],
        )
        bad_btn.click(
            lambda r, u: do_rate("bad", r, u),
            inputs=[last_result, current_user],
            outputs=[last_feedback_rating, feedback_input_row, feedback_msg],
        )

        def do_submit_feedback(expected, rating, result, user):
            if result is None or user is None:
                return gr.update(visible=False), gr.update(value="", visible=False)
            from app.db import save_feedback
            save_feedback(user.id, result.question, result.answer,
                          result.strategy_used, rating or "bad", expected)
            return gr.update(visible=False), gr.update(value="✅ 感谢反馈，将用于改进系统！", visible=True)

        submit_feedback_btn.click(
            do_submit_feedback,
            inputs=[expected_input, last_feedback_rating, last_result, current_user],
            outputs=[feedback_input_row, feedback_msg],
        )
        expected_input.submit(
            do_submit_feedback,
            inputs=[expected_input, last_feedback_rating, last_result, current_user],
            outputs=[feedback_input_row, feedback_msg],
        )

    return app


def _load_history(user):
    if user is None:
        return []
    from app.db import get_user_logs
    logs = get_user_logs(user.id, limit=50)
    return [
        [log["created_at"],
         log["question"][:55] + ("..." if len(log["question"]) > 55 else ""),
         log["strategy"], log["llm_provider"],
         log["tokens_in"] + log["tokens_out"],
         log["duration_ms"]]
        for log in logs
    ]


if __name__ == "__main__":
    import argparse as _argparse
    from pathlib import Path as _Path
    _parser = _argparse.ArgumentParser()
    _parser.add_argument("--port", type=int, default=None)
    _args, _ = _parser.parse_known_args()

    cfg = get_config()
    app = build_app()
    _downloads = str((_Path(__file__).parent.parent.parent / "data" / "downloads").resolve())
    app.launch(
        server_name=cfg["server"]["host"],
        server_port=_args.port or cfg["server"]["ui_port"],
        share=False,
        root_path="/pharmabrain",
        allowed_paths=[_downloads],
    )
