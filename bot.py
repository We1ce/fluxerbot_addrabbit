import os
import random
import urllib.request
import json
from flask import Flask, request, jsonify

app = Flask('')

# 從環境變數讀取您剛剛提供的 Fluxer Webhook 網址
# (您也可以直接把它寫死在程式碼裡)
FLUXER_WEBHOOK_URL = os.getenv("FLUXER_WEBHOOK_URL", "https://fluxer.com/api/webhooks/1583557969738465281/G2dVJGhzgNNAUryX4DxET9xY0tfq5WmZrO0AXoC5sKugYsUNZel8qeC6cJmiZHz4")

@app.route('/')
def home():
    return "Fluxer Webhook Bot is running!"

# 建立一個網址接收點 (Endpoint)，例如 /send
@app.route('/send', methods=['POST'])
def send_to_fluxer():
    try:
        # 接收外部傳來的 JSON 資料
        data = request.json
        action = data.get("action") # 例如動作是 "fortune" (運勢) 還是 "random" (隨機)
        username = data.get("username", "機器人")
        
        message_content = ""

        # 1. 處理運勢請求
        if action == "fortune":
            target = data.get("target", "某人")
            fortunes = ["大吉", "中吉", "小吉", "吉", "末吉", "凶", "大凶"]
            result = random.choice(fortunes)
            message_content = f"🔮 經過神聖的占卜，**{target}** 的今日運勢是：**{result}**！"

        # 2. 處理隨機抽籤請求
        elif action == "random":
            options = data.get("options", [])
            if options:
                chosen = random.choice(options)
                message_content = f"🎲 抽籤結果出爐：**{chosen}** 🎉"
            else:
                message_content = "❌ 沒有提供任何選項可以抽籤！"

        else:
            message_content = data.get("content", "哈囉！這是來自 Webhook 的自動訊息。")

        # 準備透過 Webhook 發送到 Fluxer
        payload = {
            "content": message_content,
            "username": username
        }
        
        req = urllib.request.Request(
            FLUXER_WEBHOOK_URL,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        
        with urllib.request.urlopen(req) as res:
            if res.status == 200 or res.status == 204:
                return jsonify({"status": "success", "message": "已成功發送至 Fluxer！"}), 200
            else:
                return jsonify({"status": "error", "message": f"發送失敗，狀態碼: {res.status}"}), 500

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)
