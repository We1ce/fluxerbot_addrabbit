import os
import json
import asyncio
import websockets
import urllib.request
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

def process_reaction(d, api_base, token):
    """ 處理單一反應的邏輯（抽離出來共用） """
    try:
        emoji_obj = d.get("emoji", {})
        if emoji_obj.get("name") == "➕":
            channel_id = d.get("channel_id")
            message_id = d.get("message_id")
            member = d.get("member", {})
            user_data = member.get("user", {})
            
            display_name = member.get("nick") or user_data.get("username", "Unknown")
            avatar_url = user_data.get("avatar_url", "")

            msg_url = f"{api_base.rstrip('/')}/channels/{channel_id}/messages/{message_id}"
            headers = {"Authorization": f"Bot {token}"}
            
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
        print(f"解析反應資料失敗: {e}")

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

                    # 2. 監聽事件
                    event_type = event.get("t")
                    
                    # 情況 A：單一反應事件
                    if event_type == "MESSAGE_REACTION_ADD":
                        print(f"收到單一反應事件: {d}")
                        process_reaction(d, API_BASE, FLUXER_TOKEN)

                    # 情況 B：批次反應事件 (依據手冊，Fluxer 常見這種包裝)
                    elif event_type == "MESSAGE_REACTION_ADD_MANY":
                        print(f"收到批次反應事件: {d}")
                        reactions = d.get("reactions", [])
                        channel_id = d.get("channel_id")
                        message_id = d.get("message_id")
                        guild_id = d.get("guild_id")
                        
                        for reaction in reactions:
                            # 把共用欄位補進去，讓 process_reaction 可以統一處理
                            reaction["channel_id"] = channel_id
                            reaction["message_id"] = message_id
                            reaction["guild_id"] = guild_id
                            process_reaction(reaction, API_BASE, FLUXER_TOKEN)

        except Exception as e:
            print(f"連線中斷或發生例外: {e}，5秒後自動重新連線...")
            await asyncio.sleep(5)

def main():
    print("主程式與網頁伺服器啟動...")
    keep_alive()
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
