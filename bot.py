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
FLUXER_GATEWAY_URL = os.getenv("FLUXER_GATEWAY_URL", "wss://gateway.fluxer.com")
FLUXER_API_BASE = "https://api.fluxer.com"

# 防呆檢查
if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！請去 Render 設定。")

async def handle_events():
    """ 連接 Fluxer Gateway 並監聽事件 """
    while True:
        try:
            print(f"正在連接 Fluxer Gateway: {FLUXER_GATEWAY_URL}...")
            async with websockets.connect(FLUXER_GATEWAY_URL) as websocket:
                
                identify_payload = {
                    "op": 2,
                    "d": {
                        "token": FLUXER_TOKEN,
                        "intents": 513
                    }
                }
                await websocket.send(json.dumps(identify_payload))
                print("已成功連線並發送身分驗證！")

                async for message in websocket:
                    event = json.loads(message)
                    event_type = event.get("t")
                    data = event.get("d", {})

                    if event_type == "MESSAGE_REACTION_ADD":
                        emoji_obj = data.get("emoji", {})
                        emoji_name = emoji_obj.get("name")
                        
                        if emoji_name == "➕":
                            channel_id = data.get("channel_id")
                            message_id = data.get("message_id")
                            member = data.get("member", {})
                            user_data = member.get("user", {})
                            
                            display_name = member.get("nick") or user_data.get("username", "Unknown")
                            avatar_url = user_data.get("avatar_url", "")

                            msg_url = f"{FLUXER_API_BASE}/channels/{channel_id}/messages/{message_id}"
                            headers = {"Authorization": f"Bot {FLUXER_TOKEN}"}
                            
                            res = requests.get(msg_url, headers=headers)
                            if res.status_code == 200:
                                original_msg = res.json()
                                content = original_msg.get("content", "")

                                webhook_url = data.get("webhook_url")
                                if webhook_url:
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
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
