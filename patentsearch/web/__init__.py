"""patentsearch Web 平台（MVC 架構、純標準函式庫 WSGI）。

分層對應：
- Model      → patentsearch.storage / models / analysis / sources
               （由 patentsearch.service 服務層統籌）
- View       → patentsearch.web.views（純函式：資料 → HTML）
- Controller → patentsearch.web.controllers（解析請求、呼叫服務、選擇視圖）

patentsearch.web.app 負責組裝：路由表、WSGI 進入點、開發伺服器。
"""
