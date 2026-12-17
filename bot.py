import asyncio
import websockets

async def test_connect():
    # 直接使用官方抓到的 gateway 網址
    uri = "wss://gateway.fluxer.com?v=1&encoding=json"
    print(f"正在嘗試純淨連線到: {uri}")
    
    try:
        # 設定 5 秒超時，如果 5 秒內沒反應就是被卡住
        async with websockets.connect(uri, ping_timeout=5) as websocket:
            print("【成功】成功與伺服器建立 WebSocket 連線！")
            
            # 試著接收第一則訊息 (通常是 Hello)
            msg = await asyncio.wait_for(websocket.recv(), timeout=5.0)
            print(f"收到伺服器的第一則訊息: {msg}")
            
    except asyncio.TimeoutError:
        print("【失敗】連線逾時 (Timeout)：伺服器沒有在 5 秒內回應任何資料。")
    except websockets.exceptions.InvalidStatusCode as e:
        print(f"【失敗】伺服器拒絕連線，HTTP 狀態碼: {e.status_code} (這代表程式有通，但伺服器端把我們擋掉了！)")
    except Exception as e:
        print(f"【失敗】發生其他錯誤: {type(e).__name__} - {e}")

if __name__ == "__main__":
    asyncio.run(test_connect())
