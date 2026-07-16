"""patentsearch — 定期專利檢索與分析輔助工具。

功能總覽：
- 多來源專利檢索（TIPO GPSS、USPTO PatentsView、本地 JSON 檔）
- 關鍵字主題（topic）管理與定期排程檢索
- SQLite 儲存與新案偵測（去重）
- IPTECH 式分析：申請趨勢、申請人排名、IPC 技術分布、
  專利佈局矩陣（申請人 × IPC）、技術熱點（年度 × IPC）、
  關鍵詞統計、新興技術成長率、各國佈局
- 產出單檔 HTML 分析報告（內嵌 SVG 圖表）與 CSV 匯出
"""

__version__ = "0.1.0"
