import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import json
import os
import threading
import websocket
import ssl
import time
from email.utils import formatdate
from urllib.parse import urlparse, urlencode
import hmac, hashlib, base64
import requests
from requests_toolbelt.multipart.encoder import MultipartEncoder
import webbrowser
import datetime
from datetime import datetime
from time import mktime
import _thread

CONFIG_FILE = "config.json"
DEFAULT_CONFIG = {
    "APPID": "829e3ba1",
    "APISecret": "OTU4ODQ4NWJlODY5N2I3NmViOWU3YzQ5",
    "APIKey": "5afb20f72136db303bea6ff757c399de"
}
USER_TYPES = ["学生", "教师", "管理员"]
GPT_URL = "wss://spark-api.xf-yun.com/v4.0/chat"
IMAGE_UNDERSTANDING_URL = "wss://spark-api.cn-huabei-1.xf-yun.com/v2.1/image"
PPT_GENERATE_URL = "https://zwapi.xfyun.cn/api/ppt/v2/create"
PPT_PROGRESS_URL = "https://zwapi.xfyun.cn/api/ppt/v2/progress"


class Config:
    def __init__(self, path=CONFIG_FILE):
        self.path = path
        self.data = DEFAULT_CONFIG.copy()
        self.load()

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, 'r', encoding='utf-8') as f:
                    self.data.update(json.load(f))
            except Exception:
                pass

    def save(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, indent=4)


class WsParam:
    def __init__(self, appid, api_key, api_secret, url):
        u = urlparse(url)
        self.appid, self.api_key, self.api_secret = appid, api_key, api_secret
        self.base_url, self.host, self.path = url, u.netloc, u.path

    def create_url(self):
        date = formatdate(timeval=None, localtime=False, usegmt=True)
        signature_origin = f"host: {self.host}\ndate: {date}\nGET {self.path} HTTP/1.1"
        signature_sha = hmac.new(
            self.api_secret.encode(), signature_origin.encode(), hashlib.sha256
        ).digest()
        signature = base64.b64encode(signature_sha).decode()
        auth_origin = (
            f'api_key="{self.api_key}", algorithm="hmac-sha256", headers="host date request-line", '
            f'signature="{signature}"'
        )
        auth_header = base64.b64encode(auth_origin.encode()).decode()
        params = urlencode({"authorization": auth_header, "date": date, "host": self.host})
        return f"{self.base_url}?{params}"


class ImageUnderstandingClient:
    def __init__(self, config, widget, callback):
        self.config = config
        self.widget = widget
        self.callback = callback
        self.image_history = []
        self.image_mode = False
        self.current_answer = ""

    def upload_image(self, path):
        try:
            with open(path, 'rb') as f:
                imagedata = f.read()
                base64_image = base64.b64encode(imagedata).decode('utf-8')
                self.image_history = [
                    {"role": "user", "content": base64_image, "content_type": "image"}
                ]
                self.image_mode = True
                self.append_to_history(f"图片已上传，现在可以针对图片提问\n")
                return True
        except Exception as e:
            self.append_to_history(f"图片上传失败: {str(e)}\n")
            return False

    def send_question(self, question):
        if not self.image_mode:
            self.append_to_history("请先上传图片\n")
            return

        self.image_history.append({"role": "user", "content": question})
        self.append_to_history(f"用户: {question}\n")
        self.append_to_history("AI: ", end="")

        # 启动新线程处理图片理解
        threading.Thread(
            target=self._run_image_understanding,
            args=(self.image_history,)
        ).start()

    def _run_image_understanding(self, messages):
        appid = self.config['APPID']
        api_key = self.config['APIKey']
        api_secret = self.config['APISecret']
        url = IMAGE_UNDERSTANDING_URL

        class Ws_Param:
            def __init__(self, APPID, APIKey, APISecret, imageunderstanding_url):
                self.APPID = APPID
                self.APIKey = APIKey
                self.APISecret = APISecret
                self.host = urlparse(imageunderstanding_url).netloc
                self.path = urlparse(imageunderstanding_url).path
                self.ImageUnderstanding_url = imageunderstanding_url

            def create_url(self):
                now = datetime.now()
                date = format_date_time(mktime(now.timetuple()))
                signature_origin = "host: " + self.host + "\n"
                signature_origin += "date: " + date + "\n"
                signature_origin += "GET " + self.path + " HTTP/1.1"
                signature_sha = hmac.new(
                    self.APISecret.encode('utf-8'),
                    signature_origin.encode('utf-8'),
                    digestmod=hashlib.sha256
                ).digest()
                signature_sha_base64 = base64.b64encode(signature_sha).decode(encoding='utf-8')
                authorization_origin = f'api_key="{self.APIKey}", algorithm="hmac-sha256", headers="host date request-line", signature="{signature_sha_base64}"'
                authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')
                v = {"authorization": authorization, "date": date, "host": self.host}
                return self.ImageUnderstanding_url + '?' + urlencode(v)

        def on_error(ws, error):
            self.append_to_history(f"\n### 错误: {error}\n")

        def on_close(ws, one, two):
            self.image_history.append({"role": "assistant", "content": self.current_answer})
            self.append_to_history("\n")

        def on_open(ws):
            data = json.dumps(gen_params(appid, messages))
            ws.send(data)

        def on_message(ws, message):
            data = json.loads(message)
            code = data['header']['code']
            if code != 0:
                error_msg = f'请求错误: {code}, {data}'
                self.append_to_history(f"\n{error_msg}\n")
                ws.close()
            else:
                choices = data["payload"]["choices"]
                status = choices["status"]
                content = choices["text"][0]["content"]
                self.current_answer += content
                self.append_to_history(content, end="")
                if status == 2:
                    ws.close()

        def gen_params(appid, question):
            return {
                "header": {"app_id": appid},
                "parameter": {
                    "chat": {
                        "domain": "imagev3",
                        "temperature": 0.5,
                        "top_k": 4,
                        "max_tokens": 2028,
                        "auditing": "default"
                    }
                },
                "payload": {
                    "message": {
                        "text": question
                    }
                }
            }

        def format_date_time(timestamp):
            return formatdate(timestamp, usegmt=True)

        wsParam = Ws_Param(appid, api_key, api_secret, url)
        websocket.enableTrace(False)
        wsUrl = wsParam.create_url()
        self.current_answer = ""

        ws = websocket.WebSocketApp(
            wsUrl,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
            on_open=on_open
        )
        ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})

    def append_to_history(self, text, end="\n"):
        if self.callback:
            self.callback(text, end)


class WsClient:
    def __init__(self, config, domain, widget):
        self.config = config
        self.domain = domain
        self.widget = widget

    def send(self, message):
        url = WsParam(
            self.config['APPID'], self.config['APIKey'], self.config['APISecret'], GPT_URL
        ).create_url()
        ws = websocket.WebSocketApp(
            url,
            on_open=lambda ws: ws.send(json.dumps(self._payload(message))),
            on_message=self._on_message,
            on_error=lambda ws, err: print("### error:", err),
            on_close=lambda ws: print("### closed ###")
        )
        threading.Thread(target=ws.run_forever, kwargs={"sslopt": {"cert_reqs": ssl.CERT_NONE}}).start()

    def _payload(self, text):
        return {
            "header": {"app_id": self.config['APPID'], "uid": "1234"},
            "parameter": {
                "chat": {"domain": "4.0Ultra", "temperature": 0.5, "max_tokens": 4096, "auditing": "default"}},
            "payload": {"message": {"text": [{"role": "user", "content": text}]}},
        }

    def _on_message(self, ws, raw):
        try:
            data = json.loads(raw)
            if data.get('header', {}).get('code') != 0:
                ws.close()
                return
            choice = data['payload']['choices']
            text = choice['text'][0].get('content', '').rstrip("\n")
            self._append(text)
            if choice.get('status') == 2:
                ws.close()
        except Exception as e:
            print("处理消息异常", e)
            ws.close()

    def _append(self, text):
        self.widget.configure(state='normal')
        self.widget.insert('end', text + "")
        self.widget.see('end')
        self.widget.configure(state='disabled')


class ChatFrame(ttk.Frame):
    def __init__(self, master, role):
        super().__init__(master)
        self.master = master
        self.role = role
        self.temp_dir = None
        self.image_uploaded = False
        self.image_client = None
        self._build_ui()

    def _build_ui(self):
        self.history = scrolledtext.ScrolledText(self, wrap=tk.WORD, state='disabled', font=('Segoe UI', 10))
        self.history.pack(expand=True, fill='both', padx=10, pady=10)

        btns = ttk.Frame(self)
        btns.pack(fill='x', padx=10)

        ttk.Button(btns, text="上传图片", style='Secondary.TButton', command=self.upload_image).pack(side='left',
                                                                                                     padx=5)
        ttk.Button(btns, text="上传文件", style='Secondary.TButton', command=lambda: self.upload('file')).pack(
            side='left', padx=5)

        if self.role == '教师':
            ttk.Button(btns, text="生成PPT教案", style='Secondary.TButton',
                       command=self.master.show_ppt_generator).pack(side='left', padx=5)
        if self.role == '管理员':
            ttk.Button(btns, text="插件信息配置", style='Secondary.TButton', command=self.master.show_config).pack(
                side='left', padx=5)

        ttk.Button(btns, text="返回登录", style='Secondary.TButton', command=self.master.show_login).pack(side='right',
                                                                                                          padx=5)

        inp = ttk.Frame(self)
        inp.pack(fill='x', padx=10, pady=10)
        self.entry = ttk.Entry(inp, font=('Segoe UI', 12))
        self.entry.pack(side='left', expand=True, fill='x', padx=5)
        self.entry.bind('<Return>', lambda e: self.send())
        ttk.Button(inp, text="发送", style='Primary.TButton', command=self.send).pack(side='left')

        # 初始化图片理解
        self.image_client = ImageUnderstandingClient(
            self.master.config.data,
            self.history,
            self.append_to_history
        )

    def upload_image(self):
        path = filedialog.askopenfilename(filetypes=[('Images', '*.jpg *.jpeg *.png')])
        if path:
            success = self.image_client.upload_image(path)
            if success:
                self.image_uploaded = True

    def upload(self, ftype):
        types = [('Images', '*.jpg *.jpeg *.png')] if ftype == 'image' else [('Text', '*.txt')]
        path = filedialog.askopenfilename(filetypes=types)
        if not path:
            return

        if ftype == 'file' and path.endswith('.txt'):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    self.append_to_history(f"上传的文件内容:\n{content}\n")
                    self.send(content)
            except Exception as e:
                messagebox.showerror("错误", f"读取文件失败: {e}")
        elif ftype == 'image':
            self.upload_image()
        else:
            self.append_to_history(f"不支持的文件类型: {path}\n")

    def send(self, msg=None):
        text = msg or self.entry.get().strip()
        if not text:
            return

        if self.image_uploaded:
            self.image_client.send_question(text)
        else:
            self.append_to_history(f"用户: {text}\n")
            WsClient(self.master.config.data, "4.0Ultra", self.history).send(text)

        # 清空输入框
        self.entry.delete(0, 'end')

    def append_to_history(self, text, end="\n"):
        self.history.configure(state='normal')
        self.history.insert('end', text + end)
        self.history.see('end')
        self.history.configure(state='disabled')


class LoginFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.master = master
        self._build_ui()

    def _build_ui(self):
        ttk.Label(self, text="登录使用人工智能教学工具", font=('Segoe UI', 16)).pack(pady=20)
        form = ttk.Frame(self)
        form.pack(pady=20)
        ttk.Label(form, text="用户名").grid(row=0, column=0, padx=5, pady=5)
        self.user = ttk.Entry(form, width=25)
        self.user.grid(row=0, column=1)
        ttk.Label(form, text="密码").grid(row=1, column=0, padx=5, pady=5)
        self.pwd = ttk.Entry(form, show='*', width=25)
        self.pwd.grid(row=1, column=1)
        ttk.Button(form, text="登录", style='Primary.TButton', command=self.login).grid(columnspan=2, pady=10)
        ttk.Button(form, text="注册", style='Secondary.TButton', command=self.master.show_register).grid(columnspan=2)

    def login(self):
        u, p = self.user.get(), self.pwd.get()
        if not u or not p:
            return messagebox.showerror("错误", "请输入用户名和密码")
        user = self.master.users.get(u)
        if not user or user['password'] != p:
            return messagebox.showerror("错误", "用户名或密码错误")
        self.master.current_user = u
        self.master.show_chat(user['type'])


class RegisterFrame(ttk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.master = master
        self._build_ui()

    def _build_ui(self):
        ttk.Label(self, text="注册用户", font=('Segoe UI', 16)).pack(pady=20)
        form = ttk.Frame(self)
        form.pack(pady=20)
        labels = ["用户名", "密码", "确认密码", "用户类型"]
        self.entries = []
        for i, lbl in enumerate(labels):
            ttk.Label(form, text=lbl).grid(row=i, column=0, padx=5, pady=5)
            if lbl == "用户类型":
                self.type_cb = ttk.Combobox(form, values=USER_TYPES, state='readonly', width=23)
                self.type_cb.current(0)
                self.type_cb.grid(row=i, column=1)
            else:
                ent = ttk.Entry(form, show='*' if '密码' in lbl else None, width=25)
                ent.grid(row=i, column=1)
                self.entries.append(ent)
        ttk.Button(form, text="注册", style='Primary.TButton', command=self.register).grid(columnspan=2, pady=10)
        ttk.Button(form, text="返回登录", style='Secondary.TButton', command=self.master.show_login).grid(columnspan=2)

    def register(self):
        uname = self.entries[0].get()
        pwd, cpwd = self.entries[1].get(), self.entries[2].get()
        utype = self.type_cb.get()
        if not uname or not pwd or not cpwd:
            return messagebox.showerror("错误", "请完整填写")
        if pwd != cpwd:
            return messagebox.showerror("错误", "两次密码不匹配")
        if uname in self.master.users:
            return messagebox.showerror("错误", "用户已存在")
        self.master.users[uname] = {'password': pwd, 'type': utype}
        messagebox.showinfo("成功", "注册成功")
        self.master.show_login()


class AIPPT:
    def __init__(self, APPId, APISecret, Text, templateId, author, output_text):
        self.APPid = APPId
        self.APISecret = APISecret
        self.text = Text
        self.templateId = templateId
        self.author = author
        self.output_text = output_text

    def get_signature(self, ts):
        try:
            auth = hashlib.md5((self.APPid + str(ts)).encode('utf-8')).hexdigest()
            return base64.b64encode(
                hmac.new(self.APISecret.encode('utf-8'), auth.encode('utf-8'), hashlib.sha1).digest()
            ).decode('utf-8')
        except Exception as e:
            print(e)
            return None

    def create_task(self):
        timestamp = int(time.time())
        signature = self.get_signature(timestamp)

        formData = MultipartEncoder(
            fields={
                "query": self.text,
                "templateId": self.templateId,
                "author": self.author,
                "isCardNote": str(True),
                "search": str(False),
                "isFigure": str(True),
                "aiImage": "normal"
            }
        )

        headers = {
            "appId": self.APPid,
            "timestamp": str(timestamp),
            "signature": signature,
            "Content-Type": formData.content_type
        }

        response = requests.post(PPT_GENERATE_URL, data=formData, headers=headers)
        resp = response.json()
        if resp.get('code') == 0:
            return resp.get('data', {}).get('sid')
        else:
            print('创建 PPT 任务失败')
            return None

    def get_result(self, task_id):
        if not task_id:
            return None

        self.append_to_output("开始轮询任务进度...")  # 添加轮询开始的提示

        while True:
            timestamp = int(time.time())
            signature = self.get_signature(timestamp)
            headers = {
                "appId": self.APPid,
                "timestamp": str(timestamp),
                "signature": signature
            }
            response = requests.get(f"{PPT_PROGRESS_URL}?sid={task_id}", headers=headers)
            resp = response.json()

            if resp.get('code') != 0:
                self.append_to_output('获取 PPT 进度失败')
                return None

            pptStatus = resp.get('data', {}).get('pptStatus', '')
            aiImageStatus = resp.get('data', {}).get('aiImageStatus', '')
            cardNoteStatus = resp.get('data', {}).get('cardNoteStatus', '')

            self.append_to_output(
                f"当前进度: PPT状态={pptStatus}, 配图状态={aiImageStatus}, 备注状态={cardNoteStatus}")  # 实时打印进度

            if pptStatus == 'done' and aiImageStatus == 'done' and cardNoteStatus == 'done':
                return resp.get('data', {}).get('pptUrl')
            else:
                time.sleep(3)

    def append_to_output(self, text):
        # 确保在主线程中更新UI
        if self.output_text.winfo_exists():  # 检查窗口是否还存在
            self.output_text.configure(state='normal')
            self.output_text.insert(tk.END, text + "\n")
            self.output_text.see(tk.END)
            self.output_text.configure(state='disabled')


class TemplateFetcherApp:
    def __init__(self, root, return_func):
        self.root = root
        self.root.title("PPT模板获取工具")
        self.return_func = return_func

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill='both', expand=True)

        # 风格选择
        ttk.Label(main_frame, text="选择风格:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.style_var = tk.StringVar()
        style_combo = ttk.Combobox(main_frame, textvariable=self.style_var, width=30)
        style_combo['values'] = ("", "简约", "卡通", "商务", "创意", "国风", "清新", "扁平", "插画", "节日")
        style_combo.current(0)
        style_combo.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=5)

        # 颜色选择
        ttk.Label(main_frame, text="选择颜色:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.color_var = tk.StringVar()
        color_combo = ttk.Combobox(main_frame, textvariable=self.color_var, width=30)
        color_combo['values'] = ("", "蓝色", "绿色", "红色", "紫色", "黑色", "灰色", "黄色", "粉色", "橙色")
        color_combo.current(2)
        color_combo.grid(row=1, column=1, sticky=(tk.W, tk.E), pady=5)

        # 行业选择
        ttk.Label(main_frame, text="选择行业:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.industry_var = tk.StringVar()
        industry_combo = ttk.Combobox(main_frame, textvariable=self.industry_var, width=30)
        industry_combo['values'] = (
            "", "科技互联网", "教育培训", "政务", "学院", "电子商务", "金融战略", "法律", "医疗健康", "文旅体育",
            "艺术广告", "人力资源", "游戏娱乐"
        )
        industry_combo.current(0)
        industry_combo.grid(row=2, column=1, sticky=(tk.W, tk.E), pady=5)

        # 操作按钮
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=3, column=0, columnspan=2, pady=10)

        self.fetch_button = ttk.Button(button_frame, text="获取模板", command=self.fetch_templates)
        self.fetch_button.pack(side=tk.LEFT, padx=5)

        self.clear_button = ttk.Button(button_frame, text="清空输出", command=self.clear_output)
        self.clear_button.pack(side=tk.LEFT, padx=5)

        self.return_button = ttk.Button(button_frame, text="返回", command=self.return_to_main)
        self.return_button.pack(side=tk.LEFT, padx=5)

        # 输出文本框
        output_frame = ttk.Frame(main_frame)
        output_frame.grid(row=4, column=0, columnspan=2, pady=10, sticky=(tk.W, tk.E))

        self.output_text = scrolledtext.ScrolledText(output_frame, height=10, width=60)
        self.output_text.pack(fill='both', expand=True)

        # 设置列权重
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(4, weight=1)

        # 初始化输出
        self.append_to_output("PPT模板获取工具已启动，选择参数后点击\"获取模板\"按钮开始")

    def append_to_output(self, text, link=None):
        self.output_text.configure(state='normal')
        if link:
            start = self.output_text.index(tk.END + "-1c")
            self.output_text.insert(tk.END, text + "\n")
            end = self.output_text.index(tk.END + "-1c")
            self.output_text.tag_add("hyperlink", start, end)
            self.output_text.tag_bind("hyperlink", "<Button-1>", lambda e, url=link: webbrowser.open(url))
        else:
            self.output_text.insert(tk.END, text + "\n")
            self.output_text.see(tk.END)
        self.output_text.configure(state='disabled')

    def clear_output(self):
        self.output_text.configure(state='normal')
        self.output_text.delete(1.0, tk.END)
        self.output_text.configure(state='disabled')

    def return_to_main(self):
        self.root.destroy()
        self.return_func()

    def fetch_templates(self):
        self.append_to_output("\n" + "=" * 50)
        self.append_to_output("开始获取模板...")

        style = self.style_var.get()
        color = self.color_var.get()
        industry = self.industry_var.get()

        self.append_to_output(f"选中的参数: 风格={style}, 颜色={color}, 行业={industry}")

        timestamp = int(time.time())
        signature = self.get_signature(timestamp)

        headers = {
            "appId": "829e3ba1",
            "timestamp": str(timestamp),
            "signature": signature,
            "Content-Type": "application/json; charset=utf-8"
        }

        data = {
            "style": style,
            "color": color,
            "industry": industry
        }

        try:
            self.append_to_output("正在发送请求...")
            response = requests.post("https://zwapi.xfyun.cn/api/ppt/v2/template/list", headers=headers,
                                     data=json.dumps(data))

            if response.status_code == 200:
                self.append_to_output("请求成功，开始解析数据...")

                response_data = response.json()
                records = response_data.get('data', {}).get('records', [])

                if not records:
                    self.append_to_output("未找到符合条件的模板")
                    return

                self.append_to_output(f"共找到 {len(records)} 个模板:")
                self.append_to_output("-" * 50)

                for record in records:
                    template_id = record.get('templateIndexId', 'N/A')
                    page_count = record.get('pageCount', 'N/A')
                    color = record.get('color', 'N/A')
                    industry = record.get('industry', 'N/A')
                    style = record.get('style', 'N/A')
                    detail_image = record.get('detailImage', '')

                    thumbnail_url = "无法解析缩略图链接"
                    try:
                        detail_image_dict = json.loads(detail_image.replace('&lt;', '<').replace('&gt;', '>'))
                        thumbnail_url = detail_image_dict.get('titleCoverImage', '')
                        if thumbnail_url:
                            thumbnail_url = thumbnail_url.split('"')[1]
                    except:
                        pass

                    self.append_to_output(f"模板ID: {template_id}")
                    self.append_to_output(f"页面数量: {page_count}")
                    self.append_to_output(f"颜色: {color}")
                    self.append_to_output(f"行业: {industry}")
                    self.append_to_output(f"风格: {style}")

                    if thumbnail_url and thumbnail_url != "无法解析缩略图链接":
                        self.append_to_output(f"缩略图: ", link=thumbnail_url)
                    else:
                        self.append_to_output(f"缩略图: {thumbnail_url}")

                    self.append_to_output("-" * 50)

                self.append_to_output("数据解析完成")
            else:
                self.append_to_output(f"请求失败，状态码：{response.status_code}")
                self.append_to_output(f"响应内容：{response.text}")

        except Exception as e:
            error_msg = f"发生错误：{str(e)}"
            self.append_to_output(error_msg)
            messagebox.showerror("错误", error_msg)

    def get_signature(self, ts):
        APPId = "829e3ba1"
        APISecret = "OTU4ODQ4NWJlODY5N2I3NmViOWU3YzQ5"
        auth = hashlib.md5((APPId + str(ts)).encode('utf-8')).hexdigest()
        return base64.b64encode(
            hmac.new(APISecret.encode('utf-8'), auth.encode('utf-8'), hashlib.sha1).digest()
        ).decode('utf-8')


class ChatApplication(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("人工智能教学应用")
        self.geometry("800x600")
        self.minsize(600, 400)
        self.config = Config()
        self.users = {}
        self.current_user = None
        self.ppt_generator_open = False
        self._init_styles()
        self._init_frames()
        self.show_login()

    def _init_styles(self):
        s = ttk.Style()
        # 设置主题为 'clam'，以支持更多样式选项
        s.theme_use('clam')

        # 定义小清新日式风格的颜色
        main_bg = '#f5f5f0'  # 主背景色，柔和的米白色
        frame_bg = '#e8e8d8'  # 框架背景色，浅米色
        text_color = '#5a5a5a'  # 文本颜色，深灰色
        accent_green = '#7fbf7f'  # 绿色强调色
        light_green = '#a8d5a8'  # 浅绿色
        soft_blue = '#a8d1e0'  # 浅蓝色
        soft_yellow = '#f0e68c'  # 浅黄色

        # 设置通用字体
        s.configure('.', font=('Yu Mincho', 10), background=main_bg, foreground=text_color)

        # 设置窗口背景
        self.configure(bg=main_bg)

        # 设置框架背景
        s.configure('TFrame', background=frame_bg)

        # 设置标签样式
        s.configure('TLabel', background=frame_bg, foreground=text_color)

        # 设置按钮样式
        s.configure('Primary.TButton', background=accent_green, foreground=text_color, font=('Yu Mincho', 10, 'bold'),
                    borderwidth=0)
        s.map('Primary.TButton', background=[('active', light_green), ('disabled', '#d8d8c8')])

        s.configure('Secondary.TButton', background=soft_blue, foreground=text_color, font=('Yu Mincho', 10),
                    borderwidth=0)
        s.map('Secondary.TButton', background=[('active', '#e0e8f0'), ('disabled', '#d8d8c8')])

        # 设置文本输入框样式
        s.configure('TEntry', fieldbackground=main_bg, foreground=text_color, insertcolor=text_color,
                    bordercolor=frame_bg)

        # 设置文本区域样式（聊天框）
        s.configure('ScrolledText', background=main_bg, foreground=text_color, insertbackground=text_color,
                    selectbackground=accent_green, selectforeground='white')

        # 设置组合框样式
        s.configure('TCombobox', selectbackground=accent_green, fieldbackground=main_bg, background=main_bg,
                    foreground=text_color)

        # 设置进度条样式
        s.configure('.Horizontal.TProgressbar', background=light_green, troughcolor=frame_bg)

        # 设置标签框架样式
        s.configure('TLabelframe', background=frame_bg, foreground=text_color)
        s.configure('TLabelframe.Label', background=frame_bg, foreground=text_color)

        # 设置表格样式
        s.configure('Treeview', background=main_bg, foreground=text_color, fieldbackground=main_bg)
        s.configure('Treeview.Heading', background=accent_green, foreground='white')

        # 设置滚动条样式
        s.configure('Vertical.TScrollbar', gripcount=0, background=frame_bg, darkcolor=frame_bg,
                    lightcolor=frame_bg, troughcolor=main_bg, bordercolor=frame_bg)
        s.configure('Horizontal.TScrollbar', gripcount=0, background=frame_bg, darkcolor=frame_bg,
                    lightcolor=frame_bg, troughcolor=main_bg, bordercolor=frame_bg)

        # 设置选项卡样式
        s.configure('TNotebook', background=main_bg, tabposition='n')
        s.configure('TNotebook.Tab', background=frame_bg, foreground=text_color, padding=[10, 4])
        s.map('TNotebook.Tab', background=[('selected', accent_green)], expand=[('selected', [1, 1, 1, 0])])
    def _init_frames(self):
        self.login_frame = LoginFrame(self)
        self.register_frame = RegisterFrame(self)
        self.chat_frames = {t: ChatFrame(self, t) for t in USER_TYPES}

    def _hide_all(self):
        self.login_frame.pack_forget()
        self.register_frame.pack_forget()
        for frame in self.chat_frames.values():
            frame.pack_forget()

    def show_login(self):
        self._hide_all()
        self.login_frame.pack(expand=True, fill='both')

    def show_register(self):
        self._hide_all()
        self.register_frame.pack(expand=True, fill='both')

    def show_chat(self, utype):
        self._hide_all()
        frame = self.chat_frames[utype]
        frame.pack(expand=True, fill='both')

    def show_config(self):
        win = tk.Toplevel(self)
        win.title("插件信息配置")
        win.geometry("400x300")
        win.transient(self);
        win.grab_set()
        form = ttk.Frame(win);
        form.pack(pady=20)
        labels = ["APPID:", "APISecret:", "APIKey:"]
        keys = ['APPID', 'APISecret', 'APIKey']
        entries = {}
        for i, lbl in enumerate(labels):
            ttk.Label(form, text=lbl).grid(row=i, column=0, sticky='e', padx=5, pady=5)
            ent = ttk.Entry(form, width=30)
            ent.grid(row=i, column=1)
            ent.insert(0, self.config.data.get(keys[i], ''))
            entries[keys[i]] = ent

        def save():
            for k, e in entries.items(): self.config.data[k] = e.get()
            self.config.save()
            messagebox.showinfo("成功", "配置已保存")
            win.destroy()

        ttk.Button(form, text="保存", style='Primary.TButton', command=save).grid(columnspan=2, pady=20)

    def show_ppt_generator(self):
        if self.ppt_generator_open:
            return
        self.ppt_generator_open = True
        ppt_window = tk.Toplevel(self)
        ppt_window.title("PPT生成器")
        ppt_window.geometry("800x600")
        ppt_window.protocol("WM_DELETE_WINDOW", lambda: self.close_ppt_generator(ppt_window))

        # 创建控件
        main_frame = ttk.Frame(ppt_window)
        main_frame.pack(fill='both', expand=True, padx=10, pady=10)

        # 左侧：输入区域
        input_frame = ttk.LabelFrame(main_frame, text="输入区域")
        input_frame.pack(side=tk.LEFT, fill='both', expand=True, padx=5, pady=5)

        # PPT 内容输入框
        ttk.Label(input_frame, text="PPT 内容:").pack(anchor=tk.W, pady=5)
        self.ppt_content_text = scrolledtext.ScrolledText(input_frame, height=15, width=40)
        self.ppt_content_text.pack(fill='both', expand=True)

        # 模板 ID 输入框
        ttk.Label(input_frame, text="模板 ID:").pack(anchor=tk.W, pady=5)
        self.template_id_entry = ttk.Entry(input_frame, width=40)
        self.template_id_entry.pack(fill='x', pady=5)

        # 作者名字输入框
        ttk.Label(input_frame, text="作者名字:").pack(anchor=tk.W, pady=5)
        self.author_entry = ttk.Entry(input_frame, width=40)
        self.author_entry.pack(fill='x', pady=5)

        # 模板 ID 查询按钮
        self.query_template_btn = ttk.Button(input_frame, text="查询模板 ID", command=self.show_template_fetcher)
        self.query_template_btn.pack(pady=5, fill='x')

        # 生成 PPT 按钮
        self.generate_ppt_btn = ttk.Button(input_frame, text="生成 PPT", command=self.generate_ppt)
        self.generate_ppt_btn.pack(pady=5, fill='x')

        # 右侧：输出区域
        output_frame = ttk.LabelFrame(main_frame, text="输出信息")
        output_frame.pack(side=tk.RIGHT, fill='both', expand=True, padx=5, pady=5)

        # 输出文本框
        self.output_text = scrolledtext.ScrolledText(output_frame, height=30, width=40)
        self.output_text.pack(fill='both', expand=True)

        # 底部：返回按钮
        btn_frame = ttk.Frame(ppt_window)
        btn_frame.pack(fill='x', pady=10)
        ttk.Button(btn_frame, text="返回", style='Secondary.TButton',
                   command=lambda: self.close_ppt_generator(ppt_window)).pack(side=tk.RIGHT, padx=10)

    def show_template_fetcher(self):
        template_window = tk.Toplevel(self)
        TemplateFetcherApp(template_window, self.return_from_template_fetcher)

    def return_from_template_fetcher(self):
        pass

    def close_ppt_generator(self, window):
        window.destroy()
        self.ppt_generator_open = False

    def generate_ppt(self):
        ppt_content = self.ppt_content_text.get("1.0", tk.END).strip()
        template_id = self.template_id_entry.get().strip()
        author = self.author_entry.get().strip()

        if not ppt_content:
            messagebox.showwarning("警告", "请输入 PPT 内容")
            return

        if not template_id:
            messagebox.showwarning("警告", "请输入模板 ID")
            return

        if not author:
            messagebox.showwarning("警告", "请输入作者名字")
            return

        self.output_text.configure(state='normal')
        self.output_text.insert(tk.END, "开始生成 PPT...\n")
        self.output_text.see(tk.END)
        self.output_text.configure(state='disabled')

        # 将output_text传递给AIPPT类
        threading.Thread(target=self._generate_ppt_in_thread,
                         args=(ppt_content, template_id, author, self.output_text)).start()

    def _generate_ppt_in_thread(self, ppt_content, template_id, author, output_text):
        APPId = self.config.data.get('APPID', '829e3ba1')
        APISecret = self.config.data.get('APISecret', 'OTU4ODQ4NWJlODY5N2I3NmViOWU3YzQ5')

        aippt = AIPPT(APPId, APISecret, ppt_content, template_id, author, output_text)  # 传递output_text
        task_id = aippt.create_task()

        if task_id:
            output_text.configure(state='normal')
            output_text.insert(tk.END, f"PPT 任务创建成功，任务 ID: {task_id}\n")
            output_text.see(tk.END)
            output_text.configure(state='disabled')

            ppt_url = aippt.get_result(task_id)
            if ppt_url:
                output_text.configure(state='normal')
                output_text.insert(tk.END, "PPT 生成完成！\n")
                output_text.see(tk.END)
                output_text.configure(state='disabled')

                self.add_hyperlink(ppt_url, output_text)  # 传递output_text
        else:
            output_text.configure(state='normal')
            output_text.insert(tk.END, "PPT 任务创建失败\n")
            output_text.see(tk.END)
            output_text.configure(state='disabled')

    def add_hyperlink(self, url, output_text):
        output_text.configure(state='normal')
        start = output_text.index(tk.END + "-1c")
        output_text.insert(tk.END, f"下载链接: {url}\n")
        end = output_text.index(tk.END + "-1c")
        output_text.tag_add("hyperlink", start, end)
        output_text.tag_bind("hyperlink", "<Button-1>", lambda e, u=url: webbrowser.open(u))
        output_text.see(tk.END)
        output_text.configure(state='disabled')


if __name__ == "__main__":
    ChatApplication().mainloop()