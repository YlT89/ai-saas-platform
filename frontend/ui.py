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
with st.sidebar:    # 类似于收纳箱，下面这四行就是它里面的工具
    st.sidebar.success(f"👤 当前用户: {st.session_state.get('username')}")
    if st.sidebar.button("退出登录"):
        st.session_state["token"] = None
        st.session_state["username"] = None
        st.rerun()
    st.header('⚙️ 系统配置')
    st.divider()
    st.subheader('📁 上传知识库文档')
    # 侧边栏加个模式切换
    st.sidebar.subheader("对话模式")
    chat_mode = st.sidebar.radio("选择模式", ["💬 通用助手 (含天气工具)", "📚 知识库 RAG"])

    if chat_mode == "📚 知识库 RAG":
        # 这里放你原来选 kb_id 的代码
        kb_list = kb_id = st.number_input("当前知识库ID", min_value=1, value=1)
    else:
        kb_id = None


    # 1、文件上传组件
    uploaded_file = st.file_uploader('选择 txt / pdf 文件', type=['txt', 'pdf'])

    # 2、上传按钮
    if st.button('开始上传并解析', use_container_width=True):
        if not uploaded_file:
            st.warning('选个文件呗伙计...')
        else:
            # 准备发给后端的 multipart
            files = {'file': (uploaded_file.name, uploaded_file.getvalue(), 'application/octet-stream')}
            headers = {"Authorization": f"Bearer {st.session_state['token']}"}

            # 3、发给 FastAPI
            with st.spinner('文件上传中...'):
                try:
                    res = requests.post(
                        url = f"{API_BASE_URL}/api/kb/{kb_id}/upload",
                        files=files,
                        headers=headers,
                        timeout=10
                    )
                    if res.status_code != 200:
                        st.error(f"上传失败，状态码: {res.status_code}")
                        st.write(f"后端返回类型: {type(res)}")  # 看看它到底是个啥
                        st.stop()
                    task_data = res.json()
                    task_id = task_data.get('task_id')
                    if not task_id:
                        st.error(f"后端没返回 task_id: {task_data}")
                        st.stop()
                    st.success('上传成功了~ 稍等后台正在处理...')

                    # 4、轮询查询进度（放进一个状态圈里）
                    with st.status('AI 正在拼命切分和向量化...', expanded=True) as status:
                        while True:
                            try:
                                # 调用时后端状态查询窗口（确保路径一致）
                                status_res = requests.get(
                                    url = f"{API_BASE_URL}/api/kb/{kb_id}/task/{task_id}/status",
                                    headers=headers,
                                    timeout=5
                                )
                                if status_res.status_code != 200:
                                    status.update(label='查询状态失败', state='error')
                                    st.error(f"查询失败: {status_res.text}")
                                    break
                                state = status_res.json().get('status')
                                if state == 'SUCCESS':
                                    st.write('弄完了，来聊天吧~')
                                    status.update(label='解析完成', state='complete', expanded=False)
                                    break
                                elif state == 'FAILURE':
                                    st.write('吆喝失败了，去看看后端日志')
                                    status.update(label='解析失败', state='error')
                                    break
                                else:
                                    # 状态是 'STARTED' 或者 'PENDING' 等，继续等
                                    status.update(label=f'AI 正在处理中... (当前状态: {state})', state='running')
                                    time.sleep(3)   # 间隔三秒查询一次
                            except requests.exceptions.RequestException as req_err:
                                    status.update(label='网络请求异常', state='error')
                                    st.error(f'查询进度网络断开: {req_err}')
                                    break

                except Exception as e:
                    st.error(f'上传请求报错: {e}')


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
            url = f"{API_BASE_URL}/api/kb/{kb_id}/chat"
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
                                content = decoded_line[6:]
                                if content == "[DONE]":
                                    break
                                full_response += content
                                # 每次拼接完，更新界面并稍微停顿 10 毫秒
                                response_placeholder.markdown(full_response + "▌")
                                time.sleep(0.01)

                    response_placeholder.markdown(full_response)
                    st.session_state['chat_history'].append({'role': 'assistant', 'content': full_response})
        except Exception as e:
            st.error(f"服务器连接失败: {e}")

