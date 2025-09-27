#!/usr/bin/env python3
"""
riot_stats.py
League of Legends statistics analyzer with asynchronous concurrent processing.
Optimized for speed with intelligent rate limiting and progress visualization.
"""

import os
import argparse
import logging
import asyncio
from statistics import mean
from typing import List, Dict, Any, Tuple

# Import our modular components
from riot_api import AsyncRiotAPI
from match_analyzer import (
    analyze_match,
    analyze_session_trends,
    analyze_champion_performance,
    analyze_death_heatmap_data
)
from data_exporter import write_events_to_csv
from utils import setup_logging, ProgressBar, format_rank_display


async def process_match_batch(api: AsyncRiotAPI, region: str, match_ids: List[str],
                            puuid: str, progress: ProgressBar, batch_size: int = 5) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Process matches in concurrent batches."""
    results = []
    all_data = []

    # Process matches in batches to avoid overwhelming the API
    for i in range(0, len(match_ids), batch_size):
        batch = match_ids[i:i + batch_size]
        progress.set_active_tasks(len(batch))

        # Create tasks for concurrent processing
        tasks = []
        for match_id in batch:
            task = api.get_match_with_timeline(region, match_id)
            tasks.append((match_id, task))

        # Process batch concurrently
        batch_results = []
        for match_id, task in tasks:
            try:
                # Track cache stats before processing
                cache_stats_before = api.cache.get_stats() if api.cache else {"hits": 0, "misses": 0}

                match_data, timeline_data = await task
                batch_results.append((match_id, match_data, timeline_data))

                # Update cache stats in progress bar
                if api.cache:
                    cache_stats_after = api.cache.get_stats()
                    new_hits = cache_stats_after["hits"] - cache_stats_before["hits"]
                    new_misses = cache_stats_after["misses"] - cache_stats_before["misses"]

                    progress.cache_hits += new_hits
                    progress.api_calls += new_misses

                progress.increment_completed()
            except Exception as e:
                logger = logging.getLogger("riot_stats")
                logger.error(f"Error processing match {match_id}: {e}")
                batch_results.append((match_id, None, None))
                progress.increment_failed()

        # Analyze matches in this batch
        for match_id, match_data, timeline_data in batch_results:
            if match_data and timeline_data:
                try:
                    m, match_events, cs_timeline, gold_timeline = analyze_match(match_data, timeline_data, puuid)

                    if m:
                        results.append(m)

                        # Add all data types to consolidated list
                        all_data.append({**m, "data_type": "match"})
                        all_data.extend(match_events)
                        all_data.extend(cs_timeline)
                        all_data.extend(gold_timeline)

                        # Update progress with match info
                        win_status = "W" if m.get("match_win", False) else "L"
                        item_info = f"{m['lane']} {m['champion']} [{win_status}] CS@10:{m['cs_at_10']} KDA:{m['kda']}"
                        progress.update(1, item_info)
                    else:
                        progress.update(1, "No data")

                except Exception as e:
                    logger.error(f"Error analyzing match {match_id}: {e}")
                    progress.update(1, f"Analysis error")
            else:
                progress.update(1, "Failed to fetch")

        # Reset active tasks after batch
        progress.set_active_tasks(0)

        # Small delay between batches to be respectful to the API
        if i + batch_size < len(match_ids):
            await asyncio.sleep(0.1)

    return results, all_data


async def analyze_account_async(summoner_name: str, platform: str, region: str,
                              api_key: str, count: int = 20) -> Tuple[List[Dict], Dict]:
    """
    Asynchronously analyze a League of Legends account.
    """
    logger = logging.getLogger("riot_stats")

    async with AsyncRiotAPI(api_key) as api:
        # Get account data
        try:
            logger.info(f"Looking up account: {summoner_name}")
            account_data = await api.get_account_by_riot_id(region, summoner_name)
            puuid = account_data["puuid"]
            logger.debug(f"Found PUUID: {puuid}")
        except Exception as e:
            logger.error(f"Failed to get account data: {e}")
            raise

        # Get current rank
        try:
            logger.info("Fetching current rank...")
            summoner_id = await api.get_summoner_by_puuid(platform, puuid)
            current_rank = await api.get_player_rank(platform, summoner_id)
            logger.debug(f"Rank data: {current_rank}")
        except Exception as e:
            logger.warning(f"Failed to get rank data: {e}")
            current_rank = {"tier": "UNKNOWN", "rank": "", "lp": 0, "wins": 0, "losses": 0, "winrate": 0}

        # Display summoner info
        logger.info(f"📊 Summoner: {summoner_name}")
        logger.info(f"🏆 Rank: {current_rank['tier']} {current_rank['rank']} ({current_rank['lp']} LP)")
        logger.info(f"📈 Ranked Stats: {current_rank['wins']}W / {current_rank['losses']}L ({current_rank['winrate']}% WR)")

        # Get match IDs
        try:
            logger.info(f"Fetching {count} recent match IDs...")
            match_ids = await api.get_match_ids(region, puuid, count)
            logger.info(f"Found {len(match_ids)} matches to analyze")
        except Exception as e:
            logger.error(f"Failed to get match IDs: {e}")
            raise

        # Setup progress bar
        progress = ProgressBar(len(match_ids), desc="Async processing matches")

        # Process matches concurrently in batches
        logger.info("🚀 Starting concurrent match processing...")
        results, all_data = await process_match_batch(api, region, match_ids, puuid, progress, batch_size=8)

        # Add rank info to results
        for result in results:
            result.update({
                "current_tier": current_rank["tier"],
                "current_rank": current_rank["rank"],
                "current_lp": current_rank["lp"]
            })

    # Advanced session analysis
    session_trends = analyze_session_trends(results)
    champion_performance = analyze_champion_performance(results)

    # Death heatmap and pattern analysis
    death_analysis = analyze_death_heatmap_data(all_data)

    # Generate aggregated statistics
    if results:
        agg = {}

        # Basic aggregations
        cs10_data = [r["cs_at_10"] for r in results if r["cs_at_10"] is not None]
        agg["avg_csm"] = mean([r["cs_per_min"] for r in results])
        agg["avg_cs10"] = mean(cs10_data) if cs10_data else "N/A"
        agg["avg_deaths_per_min"] = mean([r["deaths_per_min"] for r in results])
        agg["avg_gpm"] = mean([r["gpm"] for r in results])
        agg["avg_dpm"] = mean([r["dpm"] for r in results])

        # Advanced coaching metrics
        agg["avg_vision_score"] = round(mean([r.get("vision_score", 0) for r in results]), 1)
        agg["avg_kill_participation"] = round(mean([r.get("kill_participation", 0) for r in results]), 1)
        agg["avg_damage_per_gold"] = round(mean([r.get("damage_per_gold", 0) for r in results]), 4)
        agg["avg_gold_per_death"] = round(mean([r.get("gold_per_death", 0) for r in results]), 0)
        agg["avg_spell_efficiency"] = round(mean([r.get("spell_efficiency", 0) for r in results]), 2)
        agg["avg_back_efficiency"] = round(mean([r.get("back_efficiency", 0) for r in results]), 1)
        agg["avg_death_clustering"] = round(mean([r.get("death_clustering", 0) for r in results]), 1)
        agg["avg_solo_death_percentage"] = round(mean([r.get("solo_death_percentage", 0) for r in results]), 1)
        agg["avg_gank_success_rate"] = round(mean([r.get("gank_success_rate", 0) for r in results]), 1)
        agg["avg_objective_contest_rate"] = round(mean([r.get("objective_contest_rate", 0) for r in results]), 1)
        agg["win_rate"] = round(sum(1 for r in results if r.get("match_win", False)) / len(results) * 100, 1)

        # NUEVO: Team context and LLM coaching metrics
        agg["avg_damage_share"] = round(mean([r.get("damage_share", 0) for r in results]), 1)
        agg["avg_leadership_factor"] = round(mean([r.get("leadership_factor", 0) for r in results]), 2)
        agg["avg_carry_potential"] = round(mean([r.get("carry_potential", 0) for r in results]), 2)
        agg["avg_resilience_score"] = round(mean([r.get("resilience_score", 0) for r in results]), 2)
        agg["avg_pressure_performance"] = round(mean([r.get("pressure_performance", 0) for r in results]), 2)
        agg["avg_draft_advantage"] = round(mean([r.get("draft_advantage", 0) for r in results]), 2)
        agg["games_when_behind"] = sum(1 for r in results if r.get("team_was_behind", False))
        agg["close_games"] = sum(1 for r in results if r.get("game_was_close", False))

        # Add session trends
        agg.update(session_trends)

        # Add champion performance
        agg["champion_performance"] = champion_performance

        # Add death analysis and heatmap data
        agg["death_analysis"] = death_analysis
    else:
        agg = {}

    # Generate consolidated CSV
    base_name = summoner_name.split('#')[0]
    write_events_to_csv(all_data, f"{base_name}_complete_data.csv")

    return results, agg


async def main_async():
    """Async main entry point."""
    parser = argparse.ArgumentParser(description="League of Legends Coaching Analytics")
    parser.add_argument("--summoner", required=True, help="El Riot ID completo (p. ej. 'Nombre#Tag')")
    parser.add_argument("--platform", required=True, help="p. ej. la2")
    parser.add_argument("--region", required=True, help="p. ej. americas")
    parser.add_argument("--count", type=int, default=20, help="Number of matches to analyze")
    parser.add_argument("--key", default=os.getenv("RIOT_API_KEY"), help="Riot API key")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose logging")

    args = parser.parse_args()

    # Setup logging
    log_level = "DEBUG" if args.verbose else "INFO"
    logger = setup_logging(log_level)

    if not args.key:
        logger.error("No API key provided. Set RIOT_API_KEY environment variable or use --key")
        raise SystemExit("Necesitas RIOT API key (env RIOT_API_KEY o --key).")

    try:
        logger.info("🎮 Starting League of Legends Coaching Analytics")
        logger.info(f"Platform: {args.platform} | Region: {args.region} | Matches: {args.count}")

        # Check if aiohttp is available
        try:
            import aiohttp
        except ImportError:
            logger.error("aiohttp not installed. Install with: pip install aiohttp")
            raise SystemExit("Missing dependency: aiohttp")

        # Analyze account
        results, agg = await analyze_account_async(args.summoner, args.platform, args.region, args.key, args.count)

        # Display aggregated results
        logger.info("\n📊 Analysis Summary:")
        for k, v in (agg.items() if agg else []):
            if isinstance(v, float):
                logger.info(f"  {k}: {v:.2f}")
            elif isinstance(v, dict):
                logger.info(f"  {k}: {len(v)} champions analyzed")
            else:
                logger.info(f"  {k}: {v}")

        logger.info("✅ Analysis completed successfully!")

    except KeyboardInterrupt:
        logger.warning("Analysis interrupted by user")
    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        if args.verbose:
            import traceback
            logger.error(traceback.format_exc())
        raise SystemExit(1)


def main():
    """Sync wrapper for async main."""
    asyncio.run(main_async())


if __name__ == "__main__":
    main()