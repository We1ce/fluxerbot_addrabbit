import os
import json
import asyncio
import websockets
import urllib.request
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
API_BASE = "https://fluxer.com/api"
RAW_GATEWAY_URL = "wss://gateway.fluxer.com"

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

async def send_heartbeat(websocket, interval):
    """ 定期發送心跳保持連線 (對應剛才測出來的 heartbeat_interval) """
    try:
        while True:
            await asyncio.sleep(interval / 1000.0)
            heartbeat_payload = {"op": 1, "d": None}
            await websocket.send(json.dumps(heartbeat_payload))
            print("[心跳] 已發送 Heartbeat...")
    except asyncio.CancelledError:
        pass

async def handle_events():
    """ 24小時常駐的事件處理迴圈 """
    gateway_url = f"{RAW_GATEWAY_URL}?v=1&encoding=json"
    
    while True:
        try:
            print(f"正在連線到 Gateway: {gateway_url}")
            async with websockets.connect(gateway_url) as websocket:
                print("【成功】已與 Fluxer Gateway 建立穩定連線！")
                heartbeat_task = None

                async for message in websocket:
                    event = json.loads(message)
                    op = event.get("op")
                    d = event.get("d", {})

                    # 1. 收到 opcode 10 Hello，啟動心跳並發送 Identify
                    if op == 10:
                        interval = d.get("heartbeat_interval", 41250)
                        print(f"收到 Hello，設定心跳間隔: {interval} 毫秒")
                        
                        # 啟動背景心跳
                        if heartbeat_task:
                            heartbeat_task.cancel()
                        heartbeat_task = asyncio.create_task(send_heartbeat(websocket, interval))

                        # 發送 Identify 身分驗證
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
                        print("【上線】已成功發送 Identify 驗證封包，機器人正式上線！")

                    # 【全事件除錯模式】把伺服器傳過來的每一個事件類型都印出來
                    event_type = event.get("t")
                    event_name = event.get("op") # 有些平台用 op 代碼或 type
                    
                    # 無條件印出收到的事件
                    print(f"[收到伺服器事件] 類型(t): {event_type} | 完整資料: {event}")
                        
                        emoji_obj = d.get("emoji", {})
                        if emoji_obj.get("name") == "➕":
                            channel_id = d.get("channel_id")
                            message_id = d.get("message_id")
                            member = d.get("member", {})
                            user_data = member.get("user", {})
                            
                            display_name = member.get("nick") or user_data.get("username", "Unknown")
                            avatar_url = user_data.get("avatar_url", "")

                            msg_url = f"{API_BASE.rstrip('/')}/channels/{channel_id}/messages/{message_id}"
                            headers = {"Authorization": f"Bot {FLUXER_TOKEN}"}
                            
                            req = urllib.request.Request(msg_url, headers=headers)
                            try:
                                with urllib.request.urlopen(req, timeout=5) as msg_res:
                                    if msg_res.status == 200:
                                        original_msg = json.loads(msg_res.read().decode('utf-8'))
                                        content = original_msg.get("content", "")

                                        webhook_url = d.get("webhook_url")
                                        if webhook_url:
                                            webhook_payload = {
                                                "content": content,
                                                "username": display_name,
                                                "avatar_url": avatar_url
                                            }
                                            req_wh = urllib.request.Request(
                                                webhook_url, 
                                                data=json.dumps(webhook_payload).encode('utf-8'),
                                                headers={'Content-Type': 'application/json'},
                                                method='POST'
                                            )
                                            urllib.request.urlopen(req_wh)
                                            print(f"成功幫 {display_name} 轉發了訊息！")
                            except Exception as ex:
                                print(f"轉發訊息發生錯誤: {ex}")

        except Exception as e:
            print(f"連線中斷或發生例外: {e}，5秒後自動重新連線...")
            await asyncio.sleep(5)

def main():
    print("主程式與網頁伺服器啟動...")
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
