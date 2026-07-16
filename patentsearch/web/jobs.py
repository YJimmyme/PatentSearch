"""背景檢索工作管理：Web 觸發的「立即檢索」在執行緒中跑，頁面輪詢狀態。"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Callable, Dict, Optional

from patentsearch.config import load_config
from patentsearch.service import find_topic, run_topic
from patentsearch.storage import Store


class RunManager:
    """每個主題同時間最多一個執行中的檢索工作。"""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self._lock = threading.Lock()
        self._status: Dict[str, dict] = {}
        self._threads: Dict[str, threading.Thread] = {}

    def status(self) -> Dict[str, dict]:
        with self._lock:
            return {k: dict(v) for k, v in self._status.items()}

    def is_running(self, topic: str) -> bool:
        with self._lock:
            return self._status.get(topic, {}).get("state") == "running"

    def any_running(self) -> bool:
        with self._lock:
            return any(v.get("state") == "running"
                       for v in self._status.values())

    def start(self, topic_name: str,
              log: Callable[[str], None] = print) -> bool:
        """啟動背景檢索；該主題已在執行中則回傳 False。"""
        with self._lock:
            if self._status.get(topic_name, {}).get("state") == "running":
                return False
            self._status[topic_name] = {
                "state": "running",
                "started_at": datetime.now().isoformat(timespec="seconds"),
            }
        t = threading.Thread(target=self._work, args=(topic_name, log),
                             daemon=True, name=f"run-{topic_name}")
        with self._lock:
            self._threads[topic_name] = t
        t.start()
        return True

    def wait(self, topic_name: str, timeout: Optional[float] = None) -> None:
        """等待該主題的工作結束（測試用）。"""
        t = self._threads.get(topic_name)
        if t:
            t.join(timeout)

    def _work(self, topic_name: str, log: Callable[[str], None]) -> None:
        result: dict = {}
        error = ""
        try:
            cfg = load_config(self.config_path)   # 每次執行都讀最新設定
            with Store(cfg["storage"]["db_path"]) as store:
                topic = find_topic(cfg, store, topic_name)
                if topic is None:
                    raise ValueError(f"找不到主題：{topic_name}")
                result = run_topic(cfg, store, topic, log=log)
        except Exception as e:  # noqa: BLE001 —— 背景工作不可拋出
            error = str(e)
            log(f"背景檢索失敗（{topic_name}）：{e}")
        with self._lock:
            self._status[topic_name] = {
                "state": "error" if error else "done",
                "finished_at": datetime.now().isoformat(timespec="seconds"),
                "result": result,
                "error": error or "; ".join(result.get("errors") or []),
            }
