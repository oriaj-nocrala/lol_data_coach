#!/usr/bin/env python3
"""
riot_api_async.py
Asynchronous Riot Games API interactions with intelligent rate limiting and concurrent processing.
"""

import asyncio
import aiohttp
import logging
import time
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass

from utils import RetryableError
from cache_manager import MatchCache

logger = logging.getLogger("riot_stats")


@dataclass
class AsyncRateLimiter:
    """Async-aware rate limiter for Riot API."""

    def __init__(self, requests_per_second: int = 19, requests_per_two_minutes: int = 95):
        self.requests_per_second = requests_per_second
        self.requests_per_two_minutes = requests_per_two_minutes

        # Use asyncio-compatible tracking
        self.second_requests = []
        self.minute_requests = []
        self._lock = asyncio.Lock()

    async def wait_if_needed(self):
        """Async rate limiting with precise timestamp tracking."""
        async with self._lock:
            current_time = time.time()

            # Clean old requests
            self.second_requests = [t for t in self.second_requests if current_time - t < 1.0]
            self.minute_requests = [t for t in self.minute_requests if current_time - t < 120.0]

            # Check rate limits
            if len(self.second_requests) >= self.requests_per_second:
                sleep_time = 1.0 - (current_time - self.second_requests[0])
                if sleep_time > 0:
                    logger.debug(f"Rate limiting: sleeping {sleep_time:.2f}s")
                    await asyncio.sleep(sleep_time)
                    current_time = time.time()
                    self.second_requests = [t for t in self.second_requests if current_time - t < 1.0]

            if len(self.minute_requests) >= self.requests_per_two_minutes:
                sleep_time = 120.0 - (current_time - self.minute_requests[0])
                if sleep_time > 0:
                    logger.warning(f"Rate limit (2min): waiting {sleep_time:.1f}s")
                    await asyncio.sleep(sleep_time)
                    current_time = time.time()
                    self.minute_requests = [t for t in self.minute_requests if current_time - t < 120.0]

            # Record this request
            self.second_requests.append(current_time)
            self.minute_requests.append(current_time)


class AsyncRiotAPI:
    """Async Riot API client with intelligent rate limiting and caching."""

    def __init__(self, api_key: str, cache_enabled: bool = True):
        self.api_key = api_key
        self.rate_limiter = AsyncRateLimiter()
        self.session = None
        self.cache = MatchCache() if cache_enabled else None

    async def __aenter__(self):
        """Async context manager entry."""
        connector = aiohttp.TCPConnector(limit=20, limit_per_host=10)
        timeout = aiohttp.ClientTimeout(total=15)
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers={"X-Riot-Token": self.api_key}
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.session:
            await self.session.close()

        # Log cache stats if caching is enabled
        if self.cache:
            stats = self.cache.get_stats()
            if stats["total_requests"] > 0:
                logger.info(f"💾 Cache stats: {stats['hit_rate_percent']}% hit rate, "
                           f"{stats['files']} files, {stats['size_mb']} MB")

    async def _request(self, url: str, params: Optional[Dict] = None, max_retries: int = 3) -> Dict[str, Any]:
        """Make an async HTTP request with retry logic."""
        await self.rate_limiter.wait_if_needed()

        for attempt in range(max_retries + 1):
            try:
                logger.debug(f"Async request: {url}")

                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        return await response.json()
                    elif response.status == 429:
                        # Rate limited
                        retry_after = int(response.headers.get('Retry-After', 2))
                        if attempt < max_retries:
                            logger.warning(f"Rate limited (429). Waiting {retry_after}s...")
                            await asyncio.sleep(retry_after)
                            continue
                        else:
                            raise RetryableError(f"Rate limited after {max_retries} retries")
                    elif response.status in [503, 504]:
                        # Service unavailable or timeout
                        if attempt < max_retries:
                            delay = 2 ** attempt  # Exponential backoff
                            logger.warning(f"Service error ({response.status}). Retrying in {delay}s...")
                            await asyncio.sleep(delay)
                            continue
                        else:
                            raise RetryableError(f"Service error {response.status}")
                    elif response.status == 404:
                        error_text = await response.text()
                        raise aiohttp.ClientResponseError(
                            request_info=response.request_info,
                            history=response.history,
                            status=404,
                            message=f"Not found: {url}"
                        )
                    elif response.status == 403:
                        raise aiohttp.ClientResponseError(
                            request_info=response.request_info,
                            history=response.history,
                            status=403,
                            message="API key invalid or insufficient permissions"
                        )
                    else:
                        error_text = await response.text()
                        logger.error(f"HTTP {response.status}: {error_text}")
                        response.raise_for_status()

            except asyncio.TimeoutError:
                if attempt < max_retries:
                    delay = 2 ** attempt
                    logger.warning(f"Request timeout. Retrying in {delay}s...")
                    await asyncio.sleep(delay)
                    continue
                else:
                    raise RetryableError("Request timeout after retries")
            except aiohttp.ClientError as e:
                if attempt < max_retries:
                    delay = 2 ** attempt
                    logger.warning(f"Client error: {e}. Retrying in {delay}s...")
                    await asyncio.sleep(delay)
                    continue
                else:
                    raise

        raise RetryableError(f"Request failed after {max_retries} retries")

    async def get_account_by_riot_id(self, region: str, riot_id: str) -> Dict[str, Any]:
        """Get account information by Riot ID."""
        try:
            game_name, tag_line = riot_id.split('#')
        except ValueError:
            raise ValueError(f"Invalid Riot ID format: {riot_id}")

        url = f"https://{region}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{game_name}/{tag_line}"
        return await self._request(url)

    async def get_match_ids(self, region: str, puuid: str, count: int = 20) -> List[str]:
        """Get match IDs for a player."""
        url = f"https://{region}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids"
        params = {"count": count}
        return await self._request(url, params)

    async def get_match(self, region: str, match_id: str) -> Dict[str, Any]:
        """Get detailed match data with caching."""
        # Try cache first
        if self.cache:
            cached_data = self.cache.get("matches", match_id)
            if cached_data:
                logger.debug(f"Cache hit for match {match_id}")
                return cached_data["data"]

        # Cache miss - fetch from API
        url = f"https://{region}.api.riotgames.com/lol/match/v5/matches/{match_id}"
        data = await self._request(url)

        # Store in cache
        if self.cache and data:
            self.cache.set("matches", match_id, data)

        return data

    async def get_timeline(self, region: str, match_id: str) -> Dict[str, Any]:
        """Get match timeline data with caching."""
        # Try cache first
        if self.cache:
            cached_data = self.cache.get("timelines", match_id)
            if cached_data:
                logger.debug(f"Cache hit for timeline {match_id}")
                return cached_data["data"]

        # Cache miss - fetch from API
        url = f"https://{region}.api.riotgames.com/lol/match/v5/matches/{match_id}/timeline"
        data = await self._request(url)

        # Store in cache
        if self.cache and data:
            self.cache.set("timelines", match_id, data)

        return data

    async def get_player_rank(self, platform: str, summoner_id: str) -> Dict[str, Any]:
        """Get current rank information for a player."""
        # Use PUUID-based endpoint if ID is long enough
        if len(summoner_id) > 50:
            url = f"https://{platform}.api.riotgames.com/lol/league/v4/entries/by-puuid/{summoner_id}"
        else:
            url = f"https://{platform}.api.riotgames.com/lol/league/v4/entries/by-summoner/{summoner_id}"

        try:
            rank_data = await self._request(url)

            if not rank_data:
                return {"tier": "UNRANKED", "rank": "", "lp": 0, "wins": 0, "losses": 0, "winrate": 0}

            for queue in rank_data:
                if queue["queueType"] == "RANKED_SOLO_5x5":
                    return {
                        "tier": queue["tier"],
                        "rank": queue["rank"],
                        "lp": queue["leaguePoints"],
                        "wins": queue["wins"],
                        "losses": queue["losses"],
                        "winrate": round((queue["wins"] / (queue["wins"] + queue["losses"])) * 100, 1) if queue["wins"] + queue["losses"] > 0 else 0
                    }

            return {"tier": "UNRANKED", "rank": "", "lp": 0, "wins": 0, "losses": 0, "winrate": 0}
        except Exception as e:
            logger.warning(f"Failed to get rank: {e}")
            return {"tier": "UNKNOWN", "rank": "", "lp": 0, "wins": 0, "losses": 0, "winrate": 0}

    async def get_summoner_by_puuid(self, platform: str, puuid: str) -> str:
        """Get summoner data by PUUID."""
        url = f"https://{platform}.api.riotgames.com/lol/summoner/v4/summoners/by-puuid/{puuid}"
        summoner_data = await self._request(url)
        return summoner_data.get("id") or summoner_data.get("summonerId") or summoner_data.get("puuid")

    async def get_match_with_timeline(self, region: str, match_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Get both match and timeline data concurrently with intelligent caching."""
        # Check cache for both items first
        if self.cache:
            cached_match, cached_timeline = self.cache.get_match_and_timeline(match_id)
            if cached_match and cached_timeline:
                logger.debug(f"Full cache hit for match {match_id}")
                return cached_match, cached_timeline

        # Determine what we need to fetch
        match_data = None
        timeline_data = None
        tasks = []

        # Check individual cache hits
        if self.cache:
            cached_data = self.cache.get("matches", match_id)
            if cached_data:
                match_data = cached_data["data"]
            else:
                tasks.append(("match", self.get_match(region, match_id)))

            cached_data = self.cache.get("timelines", match_id)
            if cached_data:
                timeline_data = cached_data["data"]
            else:
                tasks.append(("timeline", self.get_timeline(region, match_id)))
        else:
            # No cache - fetch both
            tasks = [
                ("match", self.get_match(region, match_id)),
                ("timeline", self.get_timeline(region, match_id))
            ]

        # Execute remaining tasks concurrently
        if tasks:
            results = await asyncio.gather(*[task for _, task in tasks])
            for i, (task_type, _) in enumerate(tasks):
                if task_type == "match":
                    match_data = results[i]
                elif task_type == "timeline":
                    timeline_data = results[i]

        return match_data, timeline_data

    async def get_multiple_matches_with_timelines(self, region: str, match_ids: List[str]) -> List[Tuple[str, Dict[str, Any], Dict[str, Any]]]:
        """Get multiple matches with timelines concurrently."""
        tasks = []
        for match_id in match_ids:
            task = self.get_match_with_timeline(region, match_id)
            tasks.append((match_id, task))

        results = []
        for match_id, task in tasks:
            try:
                match_data, timeline_data = await task
                results.append((match_id, match_data, timeline_data))
            except Exception as e:
                logger.error(f"Failed to get data for match {match_id}: {e}")
                results.append((match_id, None, None))

        return results