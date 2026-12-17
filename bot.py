import os
import json
import asyncio
import websockets
import requests
from flask import Flask
from threading import Thread

# 1. 保持 Render 不休眠
app = Flask('')

@app.route('/')
def home():
    return "Fluxer Bot is alive!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

def keep_alive():
    t = Thread(target=run_web)
    t.start()

# 2. 從環境變數讀取 Fluxer 相關設定
FLUXER_TOKEN = os.getenv("FLUXER_TOKEN")
FLUXER_GATEWAY_URL = os.getenv("FLUXER_GATEWAY_URL", "wss://gateway.fluxer.com") # 您的 Fluxer Gateway 網址
FLUXER_API_BASE = "https://api.fluxer.com" # 您的 Fluxer API 網址 (依實際調整)

async def handle_events():
    """ 連接 Fluxer Gateway 並監聽事件 """
    while True:
        try:
            print(正在連接 Fluxer Gateway: {FLUXER_GATEWAY_URL}...)
            async with websockets.connect(FLUXER_GATEWAY_URL) as websocket:
                
                # 發送身分驗證 (通常 Gateway 連線後需要 Identify 封包，這裡依 Fluxer 規範調整)
                identify_payload = {
                    "op": 2, # 假設 Identify OP 代碼是 2 
                    "d": {
                        "token": FLUXER_TOKEN,
                        "intents": 513 # 包含訊息與反應的權限
                    }
                }
                await websocket.send(json.dumps(identify_payload))
                print("已成功連線並發送身分驗證！")

                # 開始持續接收事件
                async for message in websocket:
                    event = json.loads(message)
                    event_type = event.get("t") # 事件名稱
                    data = event.get("d", {})   # 事件資料

                    # 3. 偵測是否有使用者點擊表情符號 (MESSAGE_REACTION_ADD)
                    if event_type == "MESSAGE_REACTION_ADD":
                        emoji_obj = data.get("emoji", {})
                        emoji_name = emoji_obj.get("name")
                        
                        # 檢查是否為 ➕ 符號
                        if emoji_name == "➕":
                            channel_id = data.get("channel_id")
                            message_id = data.get("message_id")
                            member = data.get("member", {})
                            user_data = member.get("user", {})
                            
                            # 取得使用者名稱與頭貼
                            display_name = member.get("nick") or user_data.get("username", "Unknown")
                            avatar_url = user_data.get("avatar_url", "")

                            # 4. 透過 HTTP API 抓取原本的那則訊息內容
                            msg_url = f"{FLUXER_API_BASE}/channels/{channel_id}/messages/{message_id}"
                            headers = {"Authorization": f"Bot {FLUXER_TOKEN}"}
                            
                            res = requests.get(msg_url, headers=headers)
                            if res.status_code == 200:
                                original_msg = res.json()
                                content = original_msg.get("content", "")

                                # 5. 透過 Webhook 模仿使用者發送訊息
                                # 注意：您需要在該頻道預先建立好 Webhook，並取得 Webhook URL
                                webhook_url = data.get("webhook_url") # 或者是您存在環境變數中的 Webhook URL
                                
                                webhook_payload = {
                                    "content": content,
                                    "username": display_name,
                                    "avatar_url": avatar_url
                                }
                                requests.post(webhook_url, json=webhook_payload)
                                print(f"成功幫 {display_name} 轉發了訊息！")

        except Exception as e:
            print(f"連線中斷或發生錯誤: {e}，5秒後嘗試重新連線...")
            await asyncio.sleep(5)

def main():
    # 啟動保持活線的網頁
    keep_alive()
    
    # 啟動非同步的 Gateway 監聽迴圈
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
