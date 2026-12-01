import streamlit as st
import requests
import json
import time
import os

# 装修页面（可以理解为给屋里添置家具），必须放最前面
st.set_page_config(page_title="AI 知识库助手", page_icon="🤖")
st.title("🤖 我的专属 AI 知识库")

# 默认使用本地地址，如果服务器 Docker 注入了 API_BASE_URL 环境变量，就用 Docker 里的地址
API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

def parse_error(res):
    """把后端返回的错误（字符串或422列表）翻译成人话"""
    try:
        data = res.json()
        detail = data.get("detail", data)
    except Exception:
        return f"请求失败({res.status_code})"

    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):  # 422 参数校验错误
        msgs = []
        for item in detail:
            field = item.get("loc", ["未知"])[-1]
            msg = item.get("msg", "格式错误")
            # 把英文字段名翻译成中文
            cn = {"email": "邮箱", "password": "密码", "username": "用户名"}.get(field, field)
            msgs.append(f"{cn}: {msg}")
        return "； ".join(msgs)
    return str(detail)

def show_auth_page():
    st.title("🔐 欢迎使用 AI 知识库")
    st.info("请先登录或注册")

    tab1, tab2 = st.tabs(["登录", "注册"])

    with tab1:
        login_user = st.text_input("用户名", key="login_user")
        login_pwd = st.text_input("密码", type="password", key="login_pwd")
        if st.button("登录", use_container_width=True):
            # 登录用 data=
            res = requests.post(f"{API_BASE_URL}/api/auth/login", data={"username": login_user, "password": login_pwd})
            if res.status_code == 200:
                st.session_state["token"] = res.json()["access_token"]
                st.session_state["username"] = login_user
                st.success("登录成功！")
                st.rerun() # 必须刷新
            else:
                st.error("用户名或密码错误")

    with tab2:
        reg_user = st.text_input("用户名", key="reg_user")
        reg_email = st.text_input("邮箱", key="reg_email")
        reg_pwd = st.text_input("密码", type="password", key="reg_pwd")

        # 把后端的规则直接写在这，用户就不会瞎填了
        st.caption("📋 注册要求：密码至少8位，包含大写字母、小写字母和数字。")

        if st.button("注册", use_container_width=True):
            # 前端本地先拦一把，对齐后端 UserCreate 里的校验
            if len(reg_pwd) < 8:
                st.error("密码长度不能少于8位")
            elif not any(c.isupper() for c in reg_pwd):
                st.error("密码必须包含大写字母")
            elif not any(c.islower() for c in reg_pwd):
                st.error("密码必须包含小写字母")
            elif not any(c.isdigit() for c in reg_pwd):
                st.error("密码必须包含数字")
            elif "@" not in reg_email:
                st.error("请输入有效邮箱，例如 test@test.com")
            else:
                res = requests.post(f"{API_BASE_URL}/api/auth/register", json={
                    "username": reg_user,
                    "email": reg_email,
                    "password": reg_pwd
                })
                if res.status_code == 200:
                    st.success("✅ 注册成功！请去左侧 Tab 登录")
                else:
                    st.error(f"注册失败 → {parse_error(res)}")

# ================= 门卫拦截 =================
if "token" not in st.session_state:
    st.session_state["token"] = None

# 如果没有登录，只渲染登录页，然后强行停止执行
if st.session_state["token"] is None:
    show_auth_page()
    st.stop()  # 重点：程序到此为止，下面的聊天代码全部不执行！
# ============================================

# ================= 以下是登录后才会出现的主界面 =================
# 侧边栏配置
# 统一提取 headers（后面全用它）
headers = {"Authorization": f"Bearer {st.session_state['token']}"}

# 拉取当前用户信息，补全 ID
if "user_id" not in st.session_state:
    me_res = requests.get(f"{API_BASE_URL}/api/user/me", headers=headers)
    if me_res.status_code == 200:
        st.session_state["user_id"] = me_res.json()["data"]["id"]

current_user_id = st.session_state.get("user_id")

with st.sidebar:
    # 1. 用户信息与退出
    st.success(f"👤 当前用户: {st.session_state.get('username')}")
    if st.button("退出登录", use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.divider()

    # 2. 模式切换
    st.subheader("🧭 对话模式")
    chat_mode = st.radio(
        "选择模式",
        ["💬 通用助手", "📚 知识库 RAG"],
        label_visibility="collapsed"
    )

    st.divider()

    # 3. 知识库管理 (仅当选择 RAG 模式时展示)
    if chat_mode == "📚 知识库 RAG":
        st.subheader("📂 知识库")

        # 拉取知识库列表
        kb_res = requests.get(f"{API_BASE_URL}/api/kb/list", headers=headers)
        kb_list = kb_res.json() if kb_res.status_code == 200 else []

        # 映射 {名称: id}
        kb_dict = {kb["name"]: kb["id"] for kb in kb_list}
        current_kb_id = None

        if kb_dict:
            # 分两列：左边下拉框，右边垃圾桶
            col1, col2 = st.columns([4, 1])

            with col1:
                selected_kb = st.selectbox(label="确定选我嘛...", options=list(kb_dict.keys()))

            current_kb_id = kb_dict[selected_kb]  # 顺手赋个值

            # 单文档管理区域
            with st.expander("📄 当前库文档管理", expanded=False):
                # 1. 拉取当前库的文档列表
                doc_res = requests.get(f"{API_BASE_URL}/api/kb/{current_kb_id}/docs", headers=headers)
                if doc_res.status_code == 200:
                    docs = doc_res.json()
                    if not docs:
                        st.info("这个库还是空的，去传点文件吧～")
                    for doc in docs:
                        col_a, col_b = st.columns([4, 1])
                        col_a.caption(f"📃 {doc['filename']}")

                        # 1. 点叉号只标记"待确认"，不真删
                        if col_b.button("🗑", key=f"del_doc_{doc['id']}"):
                            st.session_state[f"confirm_{doc['id']}"] = True

                        # 2. 只有标记了，才渲染确认栏
                        if st.session_state.get(f"confirm_{doc['id']}"):
                            st.warning(f"确定删除「{doc['filename']}」？此操作不可恢复")
                            c1, c2 = st.columns(2)

                            if c1.button("✅ 确认删除", key=f"ok_{doc['id']}"):
                                del_res = requests.delete(
                                    f"{API_BASE_URL}/api/kb/{current_kb_id}/doc/{doc['id']}",
                                    headers=headers
                                )
                                st.session_state.pop(f"confirm_{doc['id']}", None)  # 清状态
                                if del_res.status_code == 200:
                                    st.success("已删除")
                                    st.rerun()
                                else:
                                    st.error(del_res.text)

                            if c2.button("取消", key=f"cancel_{doc['id']}"):
                                st.session_state.pop(f"confirm_{doc['id']}", None)
                                st.rerun()
                else:
                    st.error("获取文档列表失败")

            with col2:
                st.write("")  # 占位，让按钮和下拉框平齐
                # 删除按钮：删的就是当前下拉框选中的那个
                if st.button("🗑️", key="del_kb", help="删除当前知识库"):
                    res_del = requests.delete(
                        f"{API_BASE_URL}/api/kb/{current_kb_id}",
                        headers=headers
                    )
                    if res_del.status_code == 200:
                        st.success("已删除")
                        # 如果删的是正在用的库，得清一下当前状态，防止继续对话报错
                        if "kb_id" in st.session_state:
                            del st.session_state["kb_id"]
                        st.rerun()  # 刷新页面，下拉框重新拉数据
                    else:
                        st.error(f"删除失败：{res_del.text}")
        else:
            st.warning("还没有知识库哦~要不新建个玩玩？")

        # 新建知识库
        with st.expander("➕ 新建知识库"):
            new_kb_name = st.text_input("知识库名称", key="new_kb_name")
            if st.button("创建", use_container_width=True):
                if not new_kb_name.strip():
                    st.error("渍~空军佬")
                else:
                    r = requests.post(f"{API_BASE_URL}/api/kb/create", json={"name": new_kb_name}, headers=headers)
                    if r.status_code in (200, 201):
                        st.success("创建成功！")
                        st.rerun() # 刷新页面，下拉框立刻出现新库
                    else:
                        st.error(f"创建失败~~~ → {parse_error(r)}")

        # 4. 文档上传
        if current_kb_id:
            st.divider()
            st.subheader("📄 上传文档")
            uploaded_file = st.file_uploader("选择文件", type=["pdf", "txt", "md", "docx"])

            if st.button("开始上传解析", use_container_width=True) and uploaded_file:
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                upload_url = f"{API_BASE_URL}/api/kb/{current_kb_id}/upload"

                with st.spinner("正在撕咬你的文件..."):
                    r = requests.post(upload_url, files=files, headers=headers)

                if r.status_code == 200:
                    task_id = r.json().get("task_id")
                    if not task_id:
                        st.error("后端未返回 task_id，请检查接口")
                    else:
                        st.success(f"文件过去了 (Task: {task_id[:8]})")
                        status_placeholder = st.empty()

                        # 轮询状态
                        for _ in range(120):
                            status_url = f"{API_BASE_URL}/api/kb/{current_kb_id}/task/{task_id}/status"
                            status_res = requests.get(status_url, headers=headers)

                            if status_res.status_code == 200:
                                status_data = status_res.json()
                                state = status_data.get("status", "unknown")
                                status_placeholder.info(f"当前状态: {state}")

                                if state == "SUCCESS":
                                    status_placeholder.success("苦力干完了，去调戏大模型吧！")
                                    break
                                elif state == "FAILURE":
                                    status_placeholder.error("吆喝，苦力罢工了。")
                                    break
                            time.sleep(1)
                        else:
                            status_placeholder.warning("哎呀，时间到了。要不刷新一下？")
                else:
                    st.error(f"上传失败 → {parse_error(r)}")

    # 5. 系统设置与账号管理
    st.divider()
    with st.sidebar.expander("⚙️ 账号管理"):
        st.caption("修改资料")
        new_username = st.text_input("你的名字", value=st.session_state.get("username", ""))
        new_email = st.text_input("改个邮箱玩玩？", placeholder="不修改请留空")

        if st.button("保存修改", use_container_width=True):
            update_data = {"username": new_username}
            if new_email:
                update_data["email"] = new_email

            r = requests.put(f"{API_BASE_URL}/api/user/update", json=update_data, headers=headers)
            if r.status_code == 200:
                st.session_state["username"] = new_username
                st.success("更新了、更新了、别催了。渍")
                st.rerun()
            else:
                st.error(f"更新失败 → {parse_error(r)}")

        st.divider()
        st.caption("哥们你确定？")
        confirm_delete = st.checkbox("我就是要注销咋了？此操作不可逆哦~")

        if st.button("永久删除账号", type="primary", disabled=not confirm_delete, use_container_width=True):
            if not current_user_id:
                st.error("哎嘿，不好意思。要不刷新一下试试？")
            else:
                # 👈 对齐后端：/api/user/del/{uid}
                r = requests.delete(f"{API_BASE_URL}/api/user/del/{current_user_id}", headers=headers)
                if r.status_code == 200:
                    st.session_state.clear()
                    st.success("好吧，黄泉三楼一位~")
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error(f"注销失败 → {parse_error(r)}")

# 初始化聊天记录
if 'chat_history' not in st.session_state:
    st.session_state['chat_history'] = []   # 次元口袋，页面不关消息不丢

# 渲染历史信息（翻旧账，把以前的回忆拿出来）
for msg in st.session_state['chat_history']:
    st.chat_message(msg['role']).write(msg['content'])

# 聊天输入框
if question := st.chat_input('请输入你想问的问题...'):   # :=（海象运算符）如果回车消息就存起来，然后执行下面的代码

    # 1、展示用户问题
    st.session_state['chat_history'].append({'role': 'user', 'content': question})
    st.chat_message('user').write(question)

    # 2. 调用后端流式接口
    with st.chat_message("assistant"):

        response_placeholder = st.empty()
        full_response = ""

        if chat_mode == "📚 知识库 RAG":
            url = f"{API_BASE_URL}/api/kb/{current_kb_id}/chat"
        else:
            url = f"{API_BASE_URL}/api/chat/ask"

        headers = {"Authorization": f"Bearer {st.session_state['token']}"}
        data = {"question": question}

        try:
            with requests.post(url, json=data, headers=headers, stream=True) as r:
                if r.status_code != 200:
                    st.error(f"请求失败: {r.status_code}")
                else:
                    for line in r.iter_lines():
                        if line:
                            decoded_line = line.decode('utf-8')
                            if decoded_line.startswith("data: "):
                                raw = decoded_line[6:].strip()

                                # 先判 [DONE] 再 json.loads，顺序不能反
                                if raw == "[DONE]":
                                    break

                                try:
                                    payload = json.loads(raw)
                                    content = payload.get("text", "")
                                except json.JSONDecodeError:
                                    continue  # 脏数据直接跳过，不污染显存

                                full_response += content
                                response_placeholder.markdown(full_response + "▌")
                                time.sleep(0.01)

                    response_placeholder.markdown(full_response)
                    st.session_state['chat_history'].append({'role': 'assistant', 'content': full_response})
        except Exception as e:
            st.error(f"服务器连接失败: {e}")

