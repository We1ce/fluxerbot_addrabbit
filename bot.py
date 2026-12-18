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
    """ 定期發送心跳保持連線 """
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
                        
                        if heartbeat_task:
                            heartbeat_task.cancel()
                        heartbeat_task = asyncio.create_task(send_heartbeat(websocket, interval))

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

                    # 2. 監聽新訊息事件 (MESSAGE_CREATE)
                    event_type = event.get("t")
                    
                    # 印出所有事件讓您確認訊息事件的名稱（如果有需要的話可以保留）
                    if event_type:
                        print(f"[收到事件] {event_type}")

                    if event_type == "MESSAGE_CREATE":
                        content = d.get("content", "").strip()
                        
                        # 檢查訊息內容是不是 "+1"
                        if content == "+1":
                            # 檢查這則訊息是不是「回覆 (Reply)」了另一則訊息
                            # 依照類似 Discord 的架構，被回覆的訊息通常存在 message_reference 裡面
                            message_reference = d.get("message_reference")
                            
                            if message_reference:
                                channel_id = d.get("channel_id")
                                target_message_id = message_reference.get("message_id")
                                
                                # 取得發送 "+1" 的使用者資訊
                                author = d.get("author", {})
                                member = d.get("member", {})
                                display_name = member.get("nick") or author.get("username", "Unknown")
                                avatar_url = author.get("avatar_url", "")

                                # 透過 API 抓取被回覆的那「原始訊息」的內容
                                msg_url = f"{API_BASE.rstrip('/')}/channels/{channel_id}/messages/{target_message_id}"
                                headers = {"Authorization": f"Bot {FLUXER_TOKEN}"}
                                
                                req = urllib.request.Request(msg_url, headers=headers)
                                try:
                                    with urllib.request.urlopen(req, timeout=5) as msg_res:
                                        if msg_res.status == 200:
                                            original_msg = json.loads(msg_res.read().decode('utf-8'))
                                            original_content = original_msg.get("content", "")

                                            # 取得發送 "+1" 的頻道中的 Webhook 列表，或自動建立
                                            # (註：在 Fluxer 中發送訊息需要 Webhook URL，我們這裡嘗試從頻道動態取得或使用預設邏輯)
                                            webhook_url = d.get("webhook_url") # 如果事件有附帶
                                            
                                            if webhook_url and original_content:
                                                webhook_payload = {
                                                    "content": original_content,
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
                                                print(f"成功透過 +1 幫 {display_name} 轉發了訊息！")
                                                
                                                # 可選：轉發後順便把使用者打的 "+1" 刪除，讓畫面乾淨
                                                # (需額外寫 DELETE 請求，目前先省略以求穩定)
                                                
                                except Exception as ex:
                                    print(f"透過 +1 轉發訊息發生錯誤: {ex}")

        except Exception as e:
            print(f"連線中斷或發生例外: {e}，5秒後自動重新連線...")
            await asyncio.sleep(5)

def main():
    print("主程式與網頁伺服器啟動...")
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
