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

# 2. 從環境變數讀取設定
FLUXER_TOKEN = os.getenv("FLUXER_TOKEN")
FLUXER_INSTANCE = os.getenv("FLUXER_INSTANCE", "https://api.fluxer.app")

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

def discover_endpoints(instance_url):
    """ 透過端點發現機制取得真實的 API 與 Gateway 網址 """
    try:
        discovery_url = f"{instance_url.rstrip('/')}/.well-known/fluxer"
        print(f"正在進行端點發現: {discovery_url}")
        res = requests.get(discovery_url, timeout=10)
        
        if res.status_code == 200:
            data = res.json()
            api_base = data.get("endpoints", {}).get("api_public")
            gateway_url = data.get("endpoints", {}).get("gateway")
            return api_base, gateway_url
    except Exception as e:
        print(f"端點發現失敗: {e}")
    
    return "https://api.fluxer.app/v1", "wss://gateway.fluxer.app"

async def send_heartbeat(websocket, interval):
    """ 定期發送心跳保持連線 """
    try:
        while True:
            await asyncio.sleep(interval / 1000.0)
            heartbeat_payload = {"op": 1, "d": None}
            await websocket.send(json.dumps(heartbeat_payload))
            print("已發送心跳 (Heartbeat)...")
    except asyncio.CancelledError:
        pass

async def handle_events():
    while True:
        try:
            api_base, raw_gateway_url = discover_endpoints(FLUXER_INSTANCE)
            
            # 【關鍵修復】依照官方文檔要求，在 Gateway 網址後面加上連線參數
            if "?" in raw_gateway_url:
                gateway_url = f"{raw_gateway_url}&v=1&encoding=json"
            else:
                gateway_url = f"{raw_gateway_url}?v=1&encoding=json"

            print(f"API 基礎網址: {api_base}")
            print(f"最終連線 Gateway 網址: {gateway_url}")

            if not raw_gateway_url:
                print("無法取得 Gateway 網址，10秒後重試...")
                await asyncio.sleep(10)
                continue

            async with websockets.connect(gateway_url) as websocket:
                print("已成功建立 WebSocket 連線，等待 Hello 訊息...")
                heartbeat_task = None

                async for message in websocket:
                    event = json.loads(message)
                    op = event.get("op")
                    d = event.get("d", {})

                    event_type = event.get("t")
                    if event_type:
                        print(f"收到事件類型: {event_type}, 內容: {d}")

                    # 1. 收到 opcode 10 Hello，啟動心跳
                    if op == 10:
                        heartbeat_interval = d.get("heartbeat_interval", 41000)
                        print(f"收到 Hello，心跳間隔: {heartbeat_interval} 毫秒")
                        
                        heartbeat_task = asyncio.create_task(send_heartbeat(websocket, heartbeat_interval))

                        # 2. 發送 opcode 2 Identify 身分驗證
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

                    # 3. 監聽表情符號反應事件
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

                            msg_url = f"{api_base}/channels/{channel_id}/messages/{message_id}"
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
            traceback.print_exc()
            await asyncio.sleep(5)

def main():
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
