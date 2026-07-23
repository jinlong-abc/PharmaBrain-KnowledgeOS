"""
管理员后台：用户管理 + 邀请码 + Token 统计 + 查询日志。
"""
from __future__ import annotations

import gradio as gr

from app.db import (
    get_all_users, get_invite_codes, generate_invite_codes,
    get_token_stats, get_all_logs, get_feedback,
)


def build_admin_ui():
    """返回管理员后台 Block。"""

    with gr.Blocks() as admin_block:
        gr.Markdown("## 🛡 管理后台")

        with gr.Tabs():

            # ── 用户管理 ──────────────────────────────────────────
            with gr.Tab("👥 用户列表"):
                users_table = gr.Dataframe(
                    headers=["ID", "用户名", "管理员", "查询次数", "总Token消耗", "注册时间"],
                    label="",
                )
                refresh_users_btn = gr.Button("刷新", size="sm")

                def load_users():
                    rows = get_all_users()
                    return [
                        [r["id"], r["username"], "✅" if r["is_admin"] else "",
                         r["query_count"], r["total_tokens"], r["created_at"]]
                        for r in rows
                    ]

                refresh_users_btn.click(load_users, outputs=[users_table])

            # ── 邀请码管理 ────────────────────────────────────────
            with gr.Tab("🎟 邀请码"):
                with gr.Row():
                    gen_count = gr.Slider(1, 20, value=5, step=1, label="生成数量")
                    gen_btn = gr.Button("生成邀请码", variant="primary")

                new_codes_md = gr.Markdown("")
                codes_table = gr.Dataframe(
                    headers=["邀请码", "创建者", "是否使用", "使用者", "使用时间", "创建时间"],
                    label="所有邀请码",
                )
                refresh_codes_btn = gr.Button("刷新列表", size="sm")

                def do_generate(count, admin_username="admin"):
                    codes = generate_invite_codes(admin_username, int(count))
                    codes_str = "\n".join([f"- `{c}`" for c in codes])
                    return gr.update(value=f"**新生成的邀请码：**\n{codes_str}")

                def load_codes():
                    rows = get_invite_codes()
                    return [
                        [r["code"], r["created_by"],
                         "✅ 已使用" if r["is_used"] else "⬜ 未使用",
                         r["used_by"] or "", r["used_at"] or "", r["created_at"]]
                        for r in rows
                    ]

                gen_btn.click(do_generate, inputs=[gen_count], outputs=[new_codes_md])
                refresh_codes_btn.click(load_codes, outputs=[codes_table])

            # ── Token 统计 ────────────────────────────────────────
            with gr.Tab("📊 Token 消耗统计"):
                token_table = gr.Dataframe(
                    headers=["用户名", "查询次数", "输入Token", "输出Token", "总Token"],
                    label="",
                )
                refresh_token_btn = gr.Button("刷新", size="sm")

                def load_token_stats():
                    rows = get_token_stats()
                    return [
                        [r["username"], r["query_count"],
                         r["total_tokens_in"], r["total_tokens_out"], r["total_tokens"]]
                        for r in rows
                    ]

                refresh_token_btn.click(load_token_stats, outputs=[token_table])

            # ── 查询日志 ──────────────────────────────────────────
            with gr.Tab("📋 查询日志"):
                log_table = gr.Dataframe(
                    headers=["时间", "用户", "问题", "策略", "LLM",
                             "输入Token", "输出Token", "耗时(ms)", "结果数"],
                    label="最近 200 条",
                )
                refresh_log_btn = gr.Button("刷新", size="sm")

                def load_logs():
                    rows = get_all_logs(limit=200)
                    return [
                        [r["created_at"], r["username"],
                         r["question"][:50] + ("..." if len(r["question"]) > 50 else ""),
                         r["strategy"], r["llm_provider"],
                         r["tokens_in"], r["tokens_out"],
                         r["duration_ms"], r["result_count"]]
                        for r in rows
                    ]

                refresh_log_btn.click(load_logs, outputs=[log_table])

            # ── 用户反馈 ──────────────────────────────────────────
            with gr.Tab("💬 用户反馈"):
                gr.Markdown("👎 的反馈是改进 `query_library` 的直接依据。")
                feedback_table = gr.Dataframe(
                    headers=["时间", "用户", "评分", "问题", "期待答案", "策略"],
                    label="最近 200 条反馈",
                )
                refresh_fb_btn = gr.Button("刷新", size="sm")

                def load_feedback():
                    rows = get_feedback(limit=200)
                    return [
                        [r["created_at"], r["username"] or "—",
                         "👍" if r["rating"] == "good" else "👎",
                         r["question"][:60] + ("..." if len(r["question"]) > 60 else ""),
                         (r["expected"] or "")[:80],
                         r["strategy"]]
                        for r in rows
                    ]

                refresh_fb_btn.click(load_feedback, outputs=[feedback_table])

    return admin_block
