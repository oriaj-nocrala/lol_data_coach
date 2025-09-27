#!/usr/bin/env python3
"""
cache_manager.py
Intelligent caching system for League of Legends match data.
Reduces API calls and improves performance through smart cache management.
"""

import os
import json
import time
import logging
import hashlib
from typing import Dict, Any, Optional, Tuple
from pathlib import Path

logger = logging.getLogger("riot_stats")


class MatchCache:
    """Intelligent file-based cache for match data with expiration."""

    def __init__(self, cache_dir: str = ".cache", max_age_hours: int = 24):
        """
        Initialize the cache manager.

        Args:
            cache_dir: Directory to store cache files
            max_age_hours: Hours after which cache entries expire (24h default)
        """
        self.cache_dir = Path(cache_dir)
        self.max_age_seconds = max_age_hours * 3600
        self.cache_dir.mkdir(exist_ok=True)

        # Create subdirectories for different data types
        (self.cache_dir / "matches").mkdir(exist_ok=True)
        (self.cache_dir / "timelines").mkdir(exist_ok=True)
        (self.cache_dir / "ranks").mkdir(exist_ok=True)

        # Cache statistics
        self.stats = {
            "hits": 0,
            "misses": 0,
            "expired": 0,
            "stored": 0
        }

    def _get_cache_key(self, data_type: str, identifier: str) -> str:
        """Generate a cache key for the given data type and identifier."""
        # Use SHA256 to create a safe filename from the identifier
        key_hash = hashlib.sha256(identifier.encode()).hexdigest()[:16]
        return f"{data_type}_{key_hash}.json"

    def _get_cache_path(self, data_type: str, identifier: str) -> Path:
        """Get the full path for a cache file."""
        cache_key = self._get_cache_key(data_type, identifier)
        return self.cache_dir / data_type / cache_key

    def _is_expired(self, file_path: Path) -> bool:
        """Check if a cache file is expired."""
        try:
            file_age = time.time() - file_path.stat().st_mtime
            return file_age > self.max_age_seconds
        except FileNotFoundError:
            return True

    def get(self, data_type: str, identifier: str) -> Optional[Dict[str, Any]]:
        """
        Get data from cache if available and not expired.

        Args:
            data_type: Type of data (matches, timelines, ranks)
            identifier: Unique identifier (match_id, summoner_id, etc.)

        Returns:
            Cached data if available and valid, None otherwise
        """
        cache_path = self._get_cache_path(data_type, identifier)

        if not cache_path.exists():
            self.stats["misses"] += 1
            return None

        if self._is_expired(cache_path):
            logger.debug(f"Cache expired for {data_type}:{identifier}")
            self.stats["expired"] += 1
            # Clean up expired file
            try:
                cache_path.unlink()
            except FileNotFoundError:
                pass
            return None

        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.stats["hits"] += 1
            logger.debug(f"Cache hit for {data_type}:{identifier}")
            return data

        except (json.JSONDecodeError, FileNotFoundError) as e:
            logger.warning(f"Cache read error for {data_type}:{identifier}: {e}")
            self.stats["misses"] += 1
            # Clean up corrupted file
            try:
                cache_path.unlink()
            except FileNotFoundError:
                pass
            return None

    def set(self, data_type: str, identifier: str, data: Dict[str, Any]) -> bool:
        """
        Store data in cache.

        Args:
            data_type: Type of data (matches, timelines, ranks)
            identifier: Unique identifier
            data: Data to cache

        Returns:
            True if successfully cached, False otherwise
        """
        cache_path = self._get_cache_path(data_type, identifier)

        try:
            # Ensure parent directory exists
            cache_path.parent.mkdir(exist_ok=True)

            # Add metadata to cached data
            cache_entry = {
                "cached_at": time.time(),
                "identifier": identifier,
                "data": data
            }

            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(cache_entry, f, ensure_ascii=False, separators=(',', ':'))

            self.stats["stored"] += 1
            logger.debug(f"Cached {data_type}:{identifier}")
            return True

        except Exception as e:
            logger.error(f"Cache write error for {data_type}:{identifier}: {e}")
            return False

    def get_match_and_timeline(self, match_id: str) -> Tuple[Optional[Dict], Optional[Dict]]:
        """Get both match and timeline data from cache."""
        match_data = self.get("matches", match_id)
        timeline_data = self.get("timelines", match_id)

        # Only return if both are available
        if match_data and timeline_data:
            return match_data["data"], timeline_data["data"]
        return None, None

    def set_match_and_timeline(self, match_id: str, match_data: Dict, timeline_data: Dict) -> bool:
        """Store both match and timeline data in cache."""
        match_success = self.set("matches", match_id, match_data)
        timeline_success = self.set("timelines", match_id, timeline_data)
        return match_success and timeline_success

    def cleanup_expired(self) -> int:
        """Clean up all expired cache files. Returns number of files cleaned."""
        cleaned = 0

        for data_type in ["matches", "timelines", "ranks"]:
            cache_subdir = self.cache_dir / data_type
            if not cache_subdir.exists():
                continue

            for cache_file in cache_subdir.glob("*.json"):
                if self._is_expired(cache_file):
                    try:
                        cache_file.unlink()
                        cleaned += 1
                        logger.debug(f"Cleaned expired cache: {cache_file.name}")
                    except FileNotFoundError:
                        pass

        if cleaned > 0:
            logger.info(f"Cleaned up {cleaned} expired cache files")

        return cleaned

    def clear_all(self) -> int:
        """Clear all cache files. Returns number of files removed."""
        removed = 0

        for data_type in ["matches", "timelines", "ranks"]:
            cache_subdir = self.cache_dir / data_type
            if not cache_subdir.exists():
                continue

            for cache_file in cache_subdir.glob("*.json"):
                try:
                    cache_file.unlink()
                    removed += 1
                except FileNotFoundError:
                    pass

        if removed > 0:
            logger.info(f"Cleared {removed} cache files")

        # Reset stats
        self.stats = {"hits": 0, "misses": 0, "expired": 0, "stored": 0}

        return removed

    def get_cache_size(self) -> Dict[str, int]:
        """Get cache statistics including file counts and disk usage."""
        stats = {"files": 0, "size_bytes": 0}

        for data_type in ["matches", "timelines", "ranks"]:
            cache_subdir = self.cache_dir / data_type
            if not cache_subdir.exists():
                continue

            for cache_file in cache_subdir.glob("*.json"):
                try:
                    stats["files"] += 1
                    stats["size_bytes"] += cache_file.stat().st_size
                except FileNotFoundError:
                    pass

        stats["size_mb"] = round(stats["size_bytes"] / (1024 * 1024), 2)
        return stats

    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive cache statistics."""
        size_stats = self.get_cache_size()

        total_requests = self.stats["hits"] + self.stats["misses"]
        hit_rate = (self.stats["hits"] / total_requests * 100) if total_requests > 0 else 0

        return {
            **self.stats,
            "hit_rate_percent": round(hit_rate, 1),
            "total_requests": total_requests,
            **size_stats
        }

    def __enter__(self):
        """Context manager entry."""
        # Cleanup expired files on entry
        self.cleanup_expired()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        # Log final stats
        stats = self.get_stats()
        if stats["total_requests"] > 0:
            logger.info(f"Cache performance: {stats['hit_rate_percent']}% hit rate "
                       f"({stats['hits']} hits, {stats['misses']} misses)")

        # Cleanup expired files on exit
        self.cleanup_expired()