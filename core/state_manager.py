"""Dosya tabanlı durum, geçmiş ve kuyruk yönetimi.

GitHub Actions geçici dosya sisteminde çalıştığı için bu dosyalar
çalışma sonu repoya commit edilmelidir (workflow'da GH_TOKEN ile push).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List


class StateManager:
    def __init__(self, base_dir: str = "database") -> None:
        self.base_dir = base_dir
        self.state_file = os.path.join(base_dir, "state.json")
        self.history_file = os.path.join(base_dir, "history.json")
        self.queue_file = os.path.join(base_dir, "queue.json")
        os.makedirs(base_dir, exist_ok=True)

    def _read(self, path: str, default: Any) -> Any:
        if not os.path.exists(path):
            return default
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return default

    def _write(self, path: str, data: Any) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # --- state ---
    def load_state(self) -> Dict[str, Any]:
        return self._read(
            self.state_file,
            {
                "last_checked_post_id": None,
                "last_checked_at": None,
                "processed_post_ids": [],
            },
        )

    def save_state(self, state: Dict[str, Any]) -> None:
        self._write(self.state_file, state)

    def is_processed(self, post_id: str) -> bool:
        state = self.load_state()
        return post_id in state.get("processed_post_ids", [])

    def mark_processed(self, post_id: str) -> None:
        state = self.load_state()
        processed = state.get("processed_post_ids", [])
        if post_id not in processed:
            processed.append(post_id)
            # Son 500 postu tut, dosya büyümesin
            state["processed_post_ids"] = processed[-500:]
            state["last_checked_post_id"] = post_id
            from datetime import datetime, timezone

            state["last_checked_at"] = datetime.now(timezone.utc).isoformat()
        self.save_state(state)

    # --- history ---
    def load_history(self) -> Dict[str, Any]:
        return self._read(
            self.history_file,
            {"runs": []},
        )

    def append_history(self, entry: Dict[str, Any]) -> None:
        history = self.load_history()
        runs = history.get("runs", [])
        runs.append(entry)
        history["runs"] = runs[-200:]
        self._write(self.history_file, history)

    # --- queue ---
    def load_queue(self) -> Dict[str, Any]:
        return self._read(
            self.queue_file,
            {"pending": [], "done": [], "failed": []},
        )

    def save_queue(self, queue: Dict[str, Any]) -> None:
        self._write(self.queue_file, queue)

    def add_to_queue(self, item: Dict[str, Any]) -> None:
        queue = self.load_queue()
        pending = queue.get("pending", [])
        # Aynı post_id zaten kuyruğa eklenmediyse ekle
        if not any(p.get("post_id") == item.get("post_id") for p in pending):
            pending.append(item)
            queue["pending"] = pending
        self.save_queue(queue)

    def move_to_done(self, post_id: str) -> None:
        queue = self.load_queue()
        pending = [p for p in queue.get("pending", []) if p.get("post_id") != post_id]
        done = queue.get("done", [])
        done.append({"post_id": post_id})
        queue["pending"] = pending[-200:]
        queue["done"] = done[-200:]
        self.save_queue(queue)

    def move_to_failed(self, item: Dict[str, Any], error: str) -> None:
        queue = self.load_queue()
        pending = [p for p in queue.get("pending", []) if p.get("post_id") != item.get("post_id")]
        failed = queue.get("failed", [])
        failed_item = dict(item)
        failed_item["last_error"] = error
        failed.append(failed_item)
        queue["pending"] = pending[-200:]
        queue["failed"] = failed[-200:]
        self.save_queue(queue)
