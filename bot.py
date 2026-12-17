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
FLUXER_INSTANCE = os.getenv("FLUXER_INSTANCE", "https://api.fluxer.app")

if not FLUXER_TOKEN:
    raise ValueError("錯誤：找不到 FLUXER_TOKEN 環境變數！")

def discover_endpoints(instance_url):
    """ 透過端點發現機制取得真實的 API 與 Gateway 網址 """
    try:
        discovery_url = f"{instance_url.rstrip('/')}/.well-known/fluxer"
        print(f"[除錯] 準備發送 GET 請求到: {discovery_url}")
        res = requests.get(discovery_url, timeout=10)
        print(f"[除錯] 端點發現回應狀態碼: {res.status_code}")
        
        if res.status_code == 200:
            data = res.json()
            print(f"[除錯] 取得的 JSON 資料: {data}")
            api_base = data.get("endpoints", {}).get("api_public")
            gateway_url = data.get("endpoints", {}).get("gateway")
            return api_base, gateway_url
    except Exception as e:
        print(f"[除錯] 端點發現發生例外錯誤: {e}")
    
    print("[除錯] 使用備用預設網址...")
    return "https://api.fluxer.app/v1", "wss://gateway.fluxer.app"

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
            print("[除錯] 開始執行 handle_events 迴圈...")
            api_base, raw_gateway_url = discover_endpoints(FLUXER_INSTANCE)
            
            if "?" in raw_gateway_url:
                gateway_url = f"{raw_gateway_url}&v=1&encoding=json"
            else:
                gateway_url = f"{raw_gateway_url}?v=1&encoding=json"

            print(f"[除錯] API 基礎網址: {api_base}")
            print(f"[除錯] 最終連線 Gateway 網址: {gateway_url}")

            if not raw_gateway_url:
                print("[除錯] 無法取得 Gateway 網址，10秒後重試...")
                await asyncio.sleep(10)
                continue

            print(f"[除錯] 準備連接 WebSocket...")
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

        except Exception as e:
            import traceback
            print(f"[嚴重錯誤] handle_events 捕捉到例外: {e}")
            traceback.print_exc()
            await asyncio.sleep(5)

def main():
    print("[除錯] 主程式啟動，正在啟動網頁伺服器...")
    keep_alive()
    print("[除錯] 正在啟動 asyncio 事件迴圈...")
    asyncio.run(handle_events())

if __name__ == "__main__":
    main()
