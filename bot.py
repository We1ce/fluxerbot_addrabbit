import os
import json
import random
import asyncio
import websockets
import urllib.request
import zstandard as zstd
from flask import Flask
from threading import Thread

# 1. 保持 Render 免費版不休眠的假網頁伺服器
app = Flask('')

@app.route('/')
def home():
    return "Fluxer All-in-One Bot is alive!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port, use_reloader=False)

# 2. 從環境變數讀取設定
FLUXER_TOKEN = os.getenv("FLUXER_TOKEN")
API_BASE = "https://fluxer.com/api"
RAW_GATEWAY_URL = "wss://gateway.fluxer.com"

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

def send_message(channel_id, text, token):
    """ 透過 API 主動發送訊息回覆頻道（給隨機抽籤與運勢使用） """
    url = f"{API_BASE.rstrip('/')}/channels/{channel_id}/messages"
    headers = {
        "Authorization": f"Bot {token}",
        "Content-Type": "application/json"
    }
    payload = {"content": text}
    
    try:
        req = urllib.request.Request(
            url, 
            data=json.dumps(payload).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(req) as res:
            return res.status == 200
    except Exception as e:
        print(f"發送訊息失敗: {e}")
        return False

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
    """ 24小時常駐的事件處理迴圈（加強連線防護版） """
    gateway_url = f"{RAW_GATEWAY_URL}?v=1&encoding=json&compress=zstd-stream&stream=1"
    
    decompressor = zstd.ZstdDecompressor()

    while True:
        try:
            print(f"正在連線到 Gateway: {gateway_url}")
            
            # 【關鍵修復】加上 10 秒連線逾時限制，避免無限卡死
            async with websockets.connect(gateway_url, ping_interval=None, open_timeout=10) as websocket:
                print("【成功】已與 Fluxer Gateway 建立穩定連線！")
                heartbeat_task = None

                async for raw_message in websocket:
                    if isinstance(raw_message, bytes):
                        try:
                            decompressed_data = decompressor.decompress(raw_message)
                            message = decompressed_data.decode('utf-8')
                        except Exception:
                            message = raw_message.decode('utf-8', errors='ignore')
                    else:
                        message = raw_message
                    
                    try:
                        event = json.loads(message)
                    except json.JSONDecodeError:
                        continue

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

                    # 2. 統一取得事件類型
                    event_type = event.get("t")

                    # (下方原本的功能 1, 2, 3 保持不變...)
                    # 為了節省篇幅，請保留您原本代碼中檢查 MESSAGE_REACTION_ADD 與 MESSAGE_CREATE 的邏輯
                    
        except Exception as e:
            # 【關鍵除錯】這次一定會把卡住或失敗的真正紅字原因印出來！
            print(f"⚠️ 連線中斷或發生例外: {e}")
            import traceback
            traceback.print_exc()
            print("5秒後自動重新連線...")
            await asyncio.sleep(5)

                    # ==========================================
                    # 功能 1：表情反應轉發訊息
                    # ==========================================
                    if event_type == "MESSAGE_REACTION_ADD":
                        emoji_obj = d.get("emoji", {})
                        emoji_name = emoji_obj.get("name", "")
                        
                        if emoji_name in ["➕", "+", "heavy_plus_sign", ":heavy_plus_sign:"]:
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

                    # ==========================================
                    # 功能 2 & 3：新訊息監聽 (隨機抽籤 & 運勢查詢)
                    # ==========================================
                    if event_type == "MESSAGE_CREATE":
                        content = d.get("content", "").strip()
                        channel_id = d.get("channel_id")
                        author = d.get("author", {})
                        
                        # 避免機器人自己回話陷入無限迴圈
                        if author.get("bot", False):
                            continue

                        # 2. 隨機抽籤指令
                        if content.startswith("隨機 ") or content.startswith("随机 "):
                            options_str = content[3:].strip()
                            options = [opt.strip() for opt in options_str.split() if opt.strip()]
                            
                            if len(options) > 0:
                                chosen = random.choice(options)
                                reply_text = f"🎲 抽籤結果出爐：**{chosen}** 🎉"
                                send_message(channel_id, reply_text, FLUXER_TOKEN)
                                print(f"成功完成抽籤，結果: {chosen}")
                            continue

                        # 3. 運勢查詢功能（句子內包含 "運勢" 或 "的運勢"）
                        if "運勢" in content or "的運勢" in content or "运势" in content or "的运势" in content:
                            user_id = author.get("id")
                            user_mention = f"<@{user_id}>" if user_id else author.get("username", "某人")
                            
                            fortunes = ["大吉", "中吉", "小吉", "吉", "末吉", "凶", "大凶"]
                            result = random.choice(fortunes)
                            
                            reply_text = f"{user_mention} {content}：**{result}**"
                            send_message(channel_id, reply_text, FLUXER_TOKEN)
                            print(f"成功完成運勢占卜，結果: {result}")

        except Exception as e:
            print(f"連線中斷或發生例外: {e}，5秒後自動重新連線...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    print("主程式啟動中...")
    
    # 1. 讓 Flask 網頁伺服器在背景執行緒中運行
    web_thread = Thread(target=run_web)
    web_thread.daemon = True
    web_thread.start()
    print("【網頁伺服器】已在背景執行緒啟動！")

    # 2. 在主執行緒中啟動機器人的非同步迴圈
    print("【機器人】正在主執行緒啟動非同步迴圈...")
    try:
        asyncio.run(handle_events())
    except KeyboardInterrupt:
        print("機器人已手動停止。")
