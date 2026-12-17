import os
import json
import asyncio
import websockets
import requests
from flask import Flask
from threading import Thread

# 1. 保持 Render 免費版不休眠的假網頁伺服器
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

# 2. 從環境變數讀取設定
FLUXER_TOKEN = os.getenv("FLUXER_TOKEN")
# 直接使用官方預設的 API 基礎網址與 Gateway 網址
API_BASE = "https://api.fluxer.app/v1"
RAW_GATEWAY_URL = "wss://gateway.fluxer.app"

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

async def send_heartbeat(websocket, interval):
    """ 定期發送心跳保持連線 """
    try:
        while True:
            await asyncio.sleep(interval / 1000.0)
            heartbeat_payload = {"op": 1, "d": None}
            await websocket.send(json.dumps(heartbeat_payload))
            print("[除錯] 已發送心跳 (Heartbeat)...")
    except asyncio.CancelledError:
        pass

async def handle_events():
    while True:
        try:
            gateway_url = f"{RAW_GATEWAY_URL}?v=1&encoding=json"
            print(f"[除錯] 直接連線 Gateway 網址: {gateway_url}")

            async with websockets.connect(gateway_url) as websocket:
                print("[除錯] 已成功建立 WebSocket 連線，等待伺服器訊息...")

                async for message in websocket:
                    print(f"收到原始 WebSocket 訊息: {message}")
                    
                    event = json.loads(message)
                    op = event.get("op")
                    d = event.get("d", {})

                    if op == 10:
                        heartbeat_interval = d.get("heartbeat_interval", 41000)
                        print(f"收到 Hello，心跳間隔: {heartbeat_interval} 毫秒")
                        
                        asyncio.create_task(send_heartbeat(websocket, heartbeat_interval))

                        identify_payload = {
                            "op": 2,
                            "d": {
                                "token": FLUXER_TOKEN,
                                "properties": {
                                    "os": "Linux",
                                    "browser": "Fluxer Bot",
                                    "device": "desktop"
                                }
                            }
                        }
                        await websocket.send(json.dumps(identify_payload))
                        print("已發送 Identify 驗證封包！")

                    event_type = event.get("t")
                    if event_type == "MESSAGE_REACTION_ADD":
                        print(f"抓到反應事件啦！內容: {d}")
                        
                        emoji_obj = d.get("emoji", {})
                        if emoji_obj.get("name") == "➕":
                            channel_id = d.get("channel_id")
                            message_id = d.get("message_id")
                            member = d.get("member", {})
                            user_data = member.get("user", {})
                            
                            display_name = member.get("nick") or user_data.get("username", "Unknown")
                            avatar_url = user_data.get("avatar_url", "")

                            msg_url = f"{API_BASE}/channels/{channel_id}/messages/{message_id}"
                            headers = {"Authorization": f"Bot {FLUXER_TOKEN}"}
                            
                            msg_res = requests.get(msg_url, headers=headers)
                            if msg_res.status_code == 200:
                                original_msg = msg_res.json()
                                content = original_msg.get("content", "")

                                webhook_url = d.get("webhook_url")
                                if webhook_url:
                                    webhook_payload = {
                                        "content": content,
                                        "username": display_name,
                                        "avatar_url": avatar_url
                                    }
                                    requests.post(webhook_url, json=webhook_payload)
                                    print(f"成功幫 {display_name} 轉發了訊息！")

        except Exception as e:
            import traceback
            print(f"[嚴重錯誤] handle_events 捕捉到例外: {e}")
            traceback.print_exc()
            await asyncio.sleep(5)

def main():
    print("[除錯] 主程式啟動...")
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
