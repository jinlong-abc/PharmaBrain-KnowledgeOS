"""
登录 / 注册 Gradio 界面组件。
"""
from __future__ import annotations

import gradio as gr

from app.db import login_user, register_user, User


def build_auth_ui(on_login_success):
    """
    返回登录/注册 Block。
    on_login_success(user: User) 在成功后被调用。
    """
    with gr.Blocks() as auth_block:
        gr.Markdown("# 🔬 PharmaBrain KnowledgeOS")
        gr.Markdown("请登录或使用邀请码注册")

        with gr.Tabs():
            # ── 登录 Tab ──────────────────────────────────────────
            with gr.Tab("登录"):
                login_user_input = gr.Textbox(label="用户名", placeholder="admin")
                login_pass_input = gr.Textbox(label="密码", type="password")
                login_btn = gr.Button("登录", variant="primary")
                login_msg = gr.Markdown("")

                def do_login(username, password):
                    result = login_user(username.strip(), password)
                    if isinstance(result, str):
                        return gr.update(value=f"❌ {result}"), None
                    on_login_success(result)
                    return gr.update(value=f"✅ 登录成功，欢迎 {result.username}"), result

                login_btn.click(
                    do_login,
                    inputs=[login_user_input, login_pass_input],
                    outputs=[login_msg],
                )

            # ── 注册 Tab ──────────────────────────────────────────
            with gr.Tab("注册（需邀请码）"):
                reg_user_input = gr.Textbox(label="用户名")
                reg_pass_input = gr.Textbox(label="密码", type="password")
                reg_code_input = gr.Textbox(label="邀请码")
                reg_btn = gr.Button("注册", variant="primary")
                reg_msg = gr.Markdown("")

                def do_register(username, password, code):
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

    return auth_block
