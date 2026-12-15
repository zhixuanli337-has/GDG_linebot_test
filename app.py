import os
import json
from firebase_admin import credentials, firestore, initialize_app
import google.generativeai as genai
from dotenv import load_dotenv
from flask import Flask, request, abort
from linebot.v3.webhook import WebhookHandler, Event
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging.models import TextMessage
from linebot import LineBotApi, WebhookHandler
from linebot.models import (
    MessageEvent, 
    TextMessage, 
    TextSendMessage,
    ImageSendMessage)
from linebot.exceptions import InvalidSignatureError
import logging

# 加載 .env 文件中的變數
load_dotenv()

firebase_cred_str = os.getenv("FIREBASE_KEY")
firebase_initialized = False

if firebase_cred_str:
    cred_dict = json.loads(firebase_cred_str)
    cred = credentials.Certificate(cred_dict)
    initialize_app(cred)
    db = firestore.client()
    firebase_initialized = True
else:
    raise ValueError("未設定 FIREBASE_KEY")

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.1-flash-lite")

# 從環境變數中讀取 LINE 的 Channel Access Token 和 Channel Secret
line_token = os.getenv('LINE_TOKEN')
line_secret = os.getenv('LINE_SECRET')

# 檢查是否設置了環境變數
if not line_token or not line_secret:
    print(f"LINE_TOKEN: {line_token}")  # 調試輸出
    print(f"LINE_SECRET: {line_secret}")  # 調試輸出
    raise ValueError("LINE_TOKEN 或 LINE_SECRET 未設置")

# 初始化 LineBotApi 和 WebhookHandler
line_bot_api = LineBotApi(line_token)
handler = WebhookHandler(line_secret)

# 創建 Flask 應用
app = Flask(__name__)

app.logger.setLevel(logging.DEBUG)

# 設置一個路由來處理 LINE Webhook 的回調請求
@app.route("/", methods=['POST'])
def callback():
    # 取得 X-Line-Signature 標頭
    signature = request.headers['X-Line-Signature']

    # 取得請求的原始內容
    body = request.get_data(as_text=True)
    app.logger.info(f"Request body: {body}")

    # 驗證簽名並處理請求
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)

    return 'OK'

# 設置一個事件處理器來處理 TextMessage 事件
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event: Event):
    if event.message.type == "text":
        user_message = event.message.text

        doc_address = db.collection("GDG").document("W3_memory")
        doc = doc_address.get()
        if doc.exists:
            history = doc.to_dict().get("record", [])
        else:
            history = []

        response = model.generate_content(
            f"請一律使用臺灣繁體中文回答。\n\n"
            f"之前的對話：{history}\n"
            f"使用者這次的訊息：{user_message}"
        )
        reply_text = response.text if response else "抱歉，我無法回答這個問題。"

        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text=reply_text)
        )

        history.append({"user": user_message, "gemini_reply": reply_text})
        doc_address.set({"record": history})
# 應用程序入口點
if __name__ == "__main__":
    app.run(host='0.0.0.0', port=5000)
