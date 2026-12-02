import time
import hashlib
import json
from typing import Dict, Any, Optional

class PersistentPrefixCache:
    """
    Persistent and shareable prefix cache for multi-turn agent sessions.
    Supports tiered storage (memory + disk simulation), versioned KV state snapshots,
    and prefix-aware reuse across requests and sessions.
    """
    def __init__(self, storage_path: str = "./shared/prefix_cache_store.json"):
        self.storage_path = storage_path
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.load_cache()

    def _compute_prefix_key(self, prefix_text: str) -> str:
        return hashlib.sha256(prefix_text.encode("utf-8")).hexdigest()

    def get_prefix(self, prefix_text: str) -> Optional[Dict[str, Any]]:
        key = self._compute_prefix_key(prefix_text)
        entry = self.cache.get(key)
        if entry:
            entry["hit_count"] = entry.get("hit_count", 0) + 1
            entry["last_accessed"] = time.time()
            return entry["kv_state"]
        return None

    def store_prefix(self, prefix_text: str, kv_state: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None):
        key = self._compute_prefix_key(prefix_text)
        self.cache[key] = {
            "prefix_text": prefix_text,
            "kv_state": kv_state,
            "metadata": metadata or {},
            "hit_count": 0,
            "created_at": time.time(),
            "last_accessed": time.time()
        }
        self.save_cache()

    def save_cache(self):
        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, indent=2)
        except Exception as e:
            print(f"Error saving prefix cache: {e}")

    def load_cache(self):
        try:
            import os
            if os.path.exists(self.storage_path):
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.cache = json.load(f)
        except Exception as e:
            print(f"Error loading prefix cache: {e}")
            self.cache = {}

if __name__ == "__main__":
    cache = PersistentPrefixCache()
    cache.store_prefix("System: You are an advanced multi-turn agent.", {"tokens": [101, 2054, 2003], "gdn_state": "snapshot_v1"}, {"version": "1.0"})
    res = cache.get_prefix("System: You are an advanced multi-turn agent.")
    print("Prefix cache test successful:", res)
