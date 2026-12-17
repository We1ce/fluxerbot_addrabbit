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
FLUXER_API_BASE = "https://api.fluxer.com" # 請確認您的 Fluxer API 基礎網址

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

async def send_heartbeat(websocket, interval):
    """ 定期發送心跳保持連線 """
    try:
        while True:
            await asyncio.sleep(interval / 1000.0) # 毫秒轉秒
            heartbeat_payload = {"op": 1, "d": None}
            await websocket.send(json.dumps(heartbeat_payload))
            print("已發送心跳 (Heartbeat)...")
    except asyncio.CancelledError:
        pass

async def handle_events():
    """ 按照 Fluxer 官方規範連接 Gateway """
    while True:
        try:
            print("正在透過 API 取得 Gateway 網址...")
            # 步驟 1: 透過 GET /v1/gateway/bot 取得真實的 WebSocket URL
            res = requests.get(f"{FLUXER_API_BASE}/v1/gateway/bot", headers={"Authorization": f"Bot {FLUXER_TOKEN}"})
            
            if res.status_code != 200:
                print(f"取得 Gateway 失敗，HTTP 狀態碼: {res.status_code}，回應: {res.text}")
                await asyncio.sleep(10)
                continue
                
            gateway_data = res.json()
            gateway_url = gateway_data.get("url")
            print(f"成功取得 Gateway 網址: {gateway_url}")

            # 連線到 WebSocket
            async with websockets.connect(gateway_url) as websocket:
                print("已成功建立 WebSocket 連線，等待 Hello 訊息...")
                heartbeat_task = None

                async for message in websocket:
                    event = json.loads(message)
                    op = event.get("op")
                    d = event.get("d", {})

                    # 步驟 2: 收到 opcode 10 Hello，啟動心跳
                    if op == 10:
                        heartbeat_interval = d.get("heartbeat_interval", 41000)
                        print(f"收到 Hello，心跳間隔設定為: {heartbeat_interval} 毫秒")
                        
                        # 啟動背景心跳任務
                        heartbeat_task = asyncio.create_task(send_heartbeat(websocket, heartbeat_interval))

                        # 步驟 3: 發送 opcode 2 Identify 進行身分驗證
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
                        print("已發送 Identify 驗證封包，機器人正式上線！")

                    # 處理其他事件 (例如按反應)
                    event_type = event.get("t")
                    if event_type == "MESSAGE_REACTION_ADD":
                        emoji_obj = d.get("emoji", {})
                        if emoji_obj.get("name") == "➕":
                            channel_id = d.get("channel_id")
                            message_id = d.get("message_id")
                            member = d.get("member", {})
                            user_data = member.get("user", {})
                            
                            display_name = member.get("nick") or user_data.get("username", "Unknown")
                            avatar_url = user_data.get("avatar_url", "")

                            msg_url = f"{FLUXER_API_BASE}/channels/{channel_id}/messages/{message_id}"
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
            print(f"發生嚴重錯誤: {e}")
            traceback.print_exc() # 會把詳細的錯誤行數和原因完整印出來
            await asyncio.sleep(5)

def main():
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
