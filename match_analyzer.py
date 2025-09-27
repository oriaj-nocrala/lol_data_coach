#!/usr/bin/env python3
"""
match_analyzer.py
Advanced League of Legends match analysis for coaching insights.
"""

from statistics import mean


def format_time_mmss(milliseconds):
    """Convert milliseconds to MM:SS format."""
    if milliseconds is None:
        return "N/A"
    seconds = int(milliseconds / 1000)
    minutes = seconds // 60
    seconds = seconds % 60
    return f"{minutes:02d}:{seconds:02d}"


def analyze_death_patterns(events):
    """Analyze death patterns for tilt detection."""
    death_events = [e for e in events if e.get("event_type") == "death"]
    if len(death_events) < 2:
        return {"death_clustering": 0, "solo_death_percentage": 0, "tilt_score": 0}

    # Calculate death clustering (deaths within 2 minutes of each other)
    clustered_deaths = 0
    for i in range(1, len(death_events)):
        time_diff = death_events[i]["timestamp_ms"] - death_events[i-1]["timestamp_ms"]
        if time_diff < 120000:  # 2 minutes
            clustered_deaths += 1

    clustering_percentage = (clustered_deaths / len(death_events)) * 100

    # Solo deaths (no assists on killer)
    solo_deaths = sum(1 for d in death_events if d.get("assistants", 0) == 0)
    solo_death_percentage = (solo_deaths / len(death_events)) * 100 if death_events else 0

    # Tilt score combines clustering and solo deaths
    tilt_score = (clustering_percentage + solo_death_percentage) / 2

    return {
        "death_clustering": round(clustering_percentage, 1),
        "solo_death_percentage": round(solo_death_percentage, 1),
        "tilt_score": round(tilt_score, 1)
    }


def analyze_back_timing(events):
    """Analyze back timing efficiency."""
    purchases = [e for e in events if e.get("event_type") == "purchase"]
    if not purchases:
        return {"back_efficiency": 50, "avg_gold_on_back": 1000, "optimal_backs": 1}

    # Group purchases by back sessions (purchases within 60s)
    back_sessions = []
    current_session = []

    sorted_purchases = sorted(purchases, key=lambda x: x.get("timestamp_ms", 0))

    for i, purchase in enumerate(sorted_purchases):
        if not current_session:
            current_session = [purchase]
        else:
            # Si la compra está dentro de 60s de la anterior, es mismo back
            time_diff = purchase.get("timestamp_ms", 0) - current_session[-1].get("timestamp_ms", 0)
            if time_diff < 60000:  # 60 segundos
                current_session.append(purchase)
            else:
                # Nueva sesión de back
                back_sessions.append(current_session)
                current_session = [purchase]

    # Agregar última sesión
    if current_session:
        back_sessions.append(current_session)

    if not back_sessions:
        return {"back_efficiency": 50, "avg_gold_on_back": 1000, "optimal_backs": 1}

    # Calcular eficiencia basada en tipos de items comprados
    optimal_backs = 0
    total_gold_value = 0

    for session in back_sessions:
        mythic_items = sum(1 for p in session if p.get("is_mythic", False))
        legendary_items = sum(1 for p in session if p.get("is_legendary", False))

        # Back es "óptimo" si compras mythic, legendary, o >2 components
        if mythic_items > 0 or legendary_items > 0 or len(session) >= 2:
            optimal_backs += 1

        # Estimar valor (mythic~3000, legendary~2500, component~800)
        session_value = (mythic_items * 3000 + legendary_items * 2500 +
                        (len(session) - mythic_items - legendary_items) * 800)
        total_gold_value += session_value

    avg_gold_per_back = total_gold_value / len(back_sessions) if back_sessions else 1000
    efficiency = (optimal_backs / len(back_sessions)) * 100 if back_sessions else 50

    return {
        "back_efficiency": round(efficiency, 1),
        "avg_gold_on_back": round(avg_gold_per_back, 0),
        "optimal_backs": optimal_backs,
        "total_backs": len(back_sessions)
    }


def analyze_team_context(target, participants, ally_team_id):
    """Analyze team-relative performance metrics for deeper coaching insights."""
    ally_teammates = [p for p in participants if p.get("teamId") == ally_team_id and p.get("puuid") != target.get("puuid")]
    enemy_team = [p for p in participants if p.get("teamId") != ally_team_id]

    # Team aggregates
    team_total_damage = sum(p.get("totalDamageDealtToChampions", 0) for p in [target] + ally_teammates)
    team_total_gold = sum(p.get("goldEarned", 0) for p in [target] + ally_teammates)
    team_total_kills = sum(p.get("kills", 0) for p in [target] + ally_teammates)

    # Player's share of team resources/impact
    player_damage = target.get("totalDamageDealtToChampions", 0)
    player_gold = target.get("goldEarned", 0)
    player_kills = target.get("kills", 0)

    damage_share = (player_damage / team_total_damage * 100) if team_total_damage > 0 else 0
    gold_share = (player_gold / team_total_gold * 100) if team_total_gold > 0 else 0
    kill_share = (player_kills / team_total_kills * 100) if team_total_kills > 0 else 0

    # Performance relative to expected role share (jungle should have ~20% of team resources)
    role = target.get("teamPosition", "UNKNOWN")
    expected_shares = {
        "TOP": {"damage": 22, "gold": 22, "kills": 20},
        "JUNGLE": {"damage": 18, "gold": 18, "kills": 25},
        "MIDDLE": {"damage": 28, "gold": 25, "kills": 25},
        "BOTTOM": {"damage": 25, "gold": 28, "kills": 25},
        "UTILITY": {"damage": 7, "gold": 7, "kills": 5}
    }

    expected = expected_shares.get(role, {"damage": 20, "gold": 20, "kills": 20})

    damage_efficiency = damage_share / expected["damage"] if expected["damage"] > 0 else 1
    gold_efficiency = gold_share / expected["gold"] if expected["gold"] > 0 else 1
    kill_efficiency = kill_share / expected["kills"] if expected["kills"] > 0 else 1

    # Team leadership indicators
    team_avg_kda = mean([(p.get("kills", 0) + p.get("assists", 0)) / max(p.get("deaths", 1), 1)
                        for p in ally_teammates]) if ally_teammates else 1
    player_kda = (target.get("kills", 0) + target.get("assists", 0)) / max(target.get("deaths", 1), 1)

    leadership_factor = player_kda / team_avg_kda if team_avg_kda > 0 else 1

    return {
        "damage_share": round(damage_share, 1),
        "gold_share": round(gold_share, 1),
        "kill_share": round(kill_share, 1),
        "damage_efficiency": round(damage_efficiency, 2),
        "gold_efficiency": round(gold_efficiency, 2),
        "kill_efficiency": round(kill_efficiency, 2),
        "leadership_factor": round(leadership_factor, 2),
        "carry_potential": round((damage_efficiency + kill_efficiency) / 2, 2)
    }


def analyze_champion_context(target, team_compositions):
    """Analyze champion pick context for strategic coaching insights."""
    player_champion = target.get("championName", "Unknown")
    ally_comp = team_compositions.get("ally", [])
    enemy_comp = team_compositions.get("enemy", [])

    # Champion synergy scoring (simplified)
    ally_champions = [c["champion"] for c in ally_comp if c["champion"] != player_champion]
    enemy_champions = [c["champion"] for c in enemy_comp]

    # High-synergy combinations (examples - could be expanded with data)
    synergy_pairs = {
        "Nunu": ["Yasuo", "Malphite", "MissFortune", "Orianna"],
        "JarvanIV": ["Katarina", "Yasuo", "MissFortune", "Orianna"],
        "Ammu": ["MissFortune", "Katarina", "Brand", "Yasuo"],
        "Taliyah": ["Pantheon", "Shen", "TwistedFate", "Galio"]
    }

    # Counter relationships (examples)
    countered_by = {
        "Nunu": ["Graves", "Nidalee", "Kindred", "Karthus"],
        "Ammu": ["Graves", "Nidalee", "Morgana", "Sivir"],
        "JarvanIV": ["Janna", "Azir", "Gnar", "Poppy"]
    }

    # Calculate synergy score
    synergy_champions = synergy_pairs.get(player_champion, [])
    synergy_count = sum(1 for ally in ally_champions if ally in synergy_champions)
    synergy_score = min(synergy_count / 2, 1.0)  # Max 1.0 for 2+ synergies

    # Calculate counter score (lower is better)
    counter_champions = countered_by.get(player_champion, [])
    counter_count = sum(1 for enemy in enemy_champions if enemy in counter_champions)
    counter_pressure = min(counter_count / 2, 1.0)

    # Draft advantage (simplified)
    draft_advantage = synergy_score - (counter_pressure * 0.7)

    return {
        "synergy_score": round(synergy_score, 2),
        "counter_pressure": round(counter_pressure, 2),
        "draft_advantage": round(draft_advantage, 2),
        "ally_synergies": synergy_count,
        "enemy_counters": counter_count
    }


def analyze_situational_performance(target, participants, ally_team_id, timeline_json):
    """Analyze performance in different game states for coaching insights."""

    # Game state analysis (early/mid/late performance)
    game_duration = timeline_json.get("info", {}).get("frames", [])
    total_frames = len(game_duration)

    # Performance when team is behind/ahead (simplified)
    team_performance = {
        "early_game": {"player_score": 0, "team_score": 0},  # 0-15 min
        "mid_game": {"player_score": 0, "team_score": 0},     # 15-25 min
        "late_game": {"player_score": 0, "team_score": 0}     # 25+ min
    }

    # Adaptability metrics
    enemy_team = [p for p in participants if p.get("teamId") != ally_team_id]
    enemy_total_kills = sum(p.get("kills", 0) for p in enemy_team)
    ally_total_kills = sum(p.get("kills", 0) for p in participants if p.get("teamId") == ally_team_id)

    # Game pressure scenarios
    game_was_close = abs(ally_total_kills - enemy_total_kills) <= 5
    team_was_behind = ally_total_kills < enemy_total_kills

    # Player performance when team struggles
    player_deaths = target.get("deaths", 0)
    team_deaths = sum(p.get("deaths", 0) for p in participants if p.get("teamId") == ally_team_id)

    death_share = (player_deaths / team_deaths * 100) if team_deaths > 0 else 0

    # Resilience score (lower deaths when team struggles = higher resilience)
    resilience_score = max(0, 1 - (death_share / 25)) if team_was_behind else 0.8

    # Clutch performance (damage in close games)
    clutch_factor = 1.2 if game_was_close and target.get("totalDamageDealtToChampions", 0) > 15000 else 1.0

    return {
        "game_was_close": game_was_close,
        "team_was_behind": team_was_behind,
        "death_share": round(death_share, 1),
        "resilience_score": round(resilience_score, 2),
        "clutch_factor": round(clutch_factor, 2),
        "pressure_performance": round(resilience_score * clutch_factor, 2)
    }


def analyze_match(match_json, timeline_json, puuid):
    """
    Analyze a single match and return comprehensive statistics including team context.

    Returns:
        tuple: (match_stats, events, cs_timeline, gold_timeline)
    """
    info = match_json["info"]
    game_duration_s = info.get("gameDuration", 0)
    game_minutes = game_duration_s / 60 if game_duration_s else 1.0

    participants = info["participants"]
    target = None
    participantId = None
    ally_team_id = None

    # Create mapping participantId -> champion and team compositions
    participant_champions = {}
    team_compositions = {"ally": [], "enemy": []}

    for p in participants:
        pid = p.get("participantId")
        champion = p.get("championName", "Unknown")
        participant_champions[pid] = champion

        if p.get("puuid") == puuid:
            target = p
            participantId = pid
            ally_team_id = p.get("teamId")

    # Separate ally/enemy compositions after finding target
    if target:
        for p in participants:
            champion = p.get("championName", "Unknown")
            position = p.get("teamPosition", "UNKNOWN")

            if p.get("teamId") == ally_team_id:
                team_compositions["ally"].append({"champion": champion, "position": position})
            else:
                team_compositions["enemy"].append({"champion": champion, "position": position})

    if not target:
        return None, [], [], []

    # Find lane opponent for comparison
    my_position = target.get("teamPosition", "UNKNOWN")
    enemy_laner = None
    for p in participants:
        if p.get("teamId") != ally_team_id and p.get("teamPosition") == my_position:
            enemy_laner = p
            break

    # Basic match statistics
    match_stats = {
        "match_id": match_json["metadata"]["matchId"],
        "champion": target.get("championName", "Unknown"),
        "lane": target.get("teamPosition", "N/A"),
        "kills": target.get("kills", 0),
        "deaths": target.get("deaths", 0),
        "assists": target.get("assists", 0),
        "cs": target.get("totalMinionsKilled", 0) + target.get("neutralMinionsKilled", 0),
        "gold_earned": target.get("goldEarned", 0),
        "damage_dealt": target.get("totalDamageDealtToChampions", 0),
        "damage_taken": target.get("totalDamageTaken", 0),
        "vision_score": target.get("visionScore", 0),
        "game_duration_minutes": game_minutes,
        "match_win": target.get("win", False),
        "team_compositions": team_compositions
    }

    # Calculate derived metrics
    kda = (match_stats["kills"] + match_stats["assists"]) / max(match_stats["deaths"], 1)
    match_stats["kda"] = round(kda, 2)
    match_stats["cs_per_min"] = round(match_stats["cs"] / game_minutes, 2)
    match_stats["gpm"] = round(match_stats["gold_earned"] / game_minutes, 2)
    match_stats["dpm"] = round(match_stats["damage_dealt"] / game_minutes, 2)
    match_stats["deaths_per_min"] = round(match_stats["deaths"] / game_minutes, 3)

    # Team kill participation
    team_kills = sum(p.get("kills", 0) for p in participants if p.get("teamId") == ally_team_id)
    match_stats["kill_participation"] = round((match_stats["kills"] + match_stats["assists"]) / max(team_kills, 1) * 100, 1)

    # Advanced metrics
    match_stats["damage_per_gold"] = round(match_stats["damage_dealt"] / max(match_stats["gold_earned"], 1), 4)
    match_stats["gold_per_death"] = round(match_stats["gold_earned"] / max(match_stats["deaths"], 1), 0)

    # Enemy comparison
    if enemy_laner:
        enemy_kills = enemy_laner.get("kills", 0)
        enemy_deaths = enemy_laner.get("deaths", 0)
        enemy_assists = enemy_laner.get("assists", 0)
        enemy_cs = enemy_laner.get("totalMinionsKilled", 0) + enemy_laner.get("neutralMinionsKilled", 0)
        enemy_gold = enemy_laner.get("goldEarned", 0)
        enemy_damage = enemy_laner.get("totalDamageDealtToChampions", 0)

        match_stats["enemy_champion"] = enemy_laner.get("championName", "Unknown")
        match_stats["cs_diff"] = match_stats["cs"] - enemy_cs
        match_stats["gold_diff"] = match_stats["gold_earned"] - enemy_gold
        match_stats["damage_diff"] = match_stats["damage_dealt"] - enemy_damage
        match_stats["kda_diff"] = kda - ((enemy_kills + enemy_assists) / max(enemy_deaths, 1))
    else:
        match_stats["enemy_champion"] = "Unknown"
        match_stats["cs_diff"] = 0
        match_stats["gold_diff"] = 0
        match_stats["damage_diff"] = 0
        match_stats["kda_diff"] = 0

    # Timeline analysis
    events = []
    cs_timeline = []
    gold_timeline = []

    if timeline_json and "info" in timeline_json:
        frames = timeline_json["info"]["frames"]

        # Extract CS and gold at each minute
        for minute, frame in enumerate(frames):
            participant_frames = frame.get("participantFrames", {})
            if str(participantId) in participant_frames:
                pf = participant_frames[str(participantId)]
                cs_at_minute = pf.get("minionsKilled", 0) + pf.get("jungleMinionsKilled", 0)
                gold_at_minute = pf.get("totalGold", 0)

                cs_timeline.append({
                    "match_id": match_stats["match_id"],
                    "minute": minute,
                    "value": cs_at_minute,
                    "data_type": "cs_timeline"
                })

                gold_timeline.append({
                    "match_id": match_stats["match_id"],
                    "minute": minute,
                    "value": gold_at_minute,
                    "data_type": "gold_timeline"
                })

        # CS@10
        if len(cs_timeline) > 10:
            match_stats["cs_at_10"] = cs_timeline[10]["value"]
        else:
            match_stats["cs_at_10"] = None

        # Extract events (deaths and purchases)
        for frame in frames:
            for event in frame.get("events", []):
                if event.get("type") == "CHAMPION_KILL" and event.get("victimId") == participantId:
                    # Death event with enhanced data for heatmap and analysis
                    killer_id = event.get("killerId", 0)
                    assistants_ids = event.get("assistingParticipantIds", [])
                    assistants_count = len(assistants_ids)
                    death_timestamp = event.get("timestamp", 0)

                    # Get killer and victim champion names
                    killer_champion = participant_champions.get(killer_id, "Unknown")
                    victim_champion = participant_champions.get(participantId, "Unknown")

                    # Position data for heatmap
                    position = event.get("position", {})
                    pos_x = position.get("x", 0)
                    pos_y = position.get("y", 0)

                    # Detect solo death vs teamfight
                    # Solo death: 0-1 assistants, Teamfight: 2+ assistants
                    is_solo_death = assistants_count <= 1
                    basic_context = "solo" if is_solo_death else "teamfight"

                    # Calculate minute for analysis
                    minute = death_timestamp // 60000

                    # 🔴 CRUCIAL: Objective context detection
                    objective_context = get_objective_context(pos_x, pos_y, minute, frames)

                    # 🟡 Gold/XP difference at death moment
                    economy_data = calculate_gold_xp_at_death(participantId, death_timestamp, frames)

                    events.append({
                        "match_id": match_stats["match_id"],
                        "event_type": "death",
                        "timestamp": format_time_mmss(death_timestamp),
                        "timestamp_ms": death_timestamp,
                        "minute": minute,
                        "victim_champion": victim_champion,
                        "victim_participant_id": participantId,
                        "killer_champion": killer_champion,
                        "killer_participant_id": killer_id,
                        "assistants_count": assistants_count,
                        "assistants_ids": assistants_ids,
                        "death_context": basic_context,
                        "is_solo_death": is_solo_death,
                        "position_x": pos_x,
                        "position_y": pos_y,
                        "location": f"({pos_x}, {pos_y})",
                        # 🔴 CRUCIAL: Objective context
                        "near_objective": objective_context,
                        "objective_priority": "high" if objective_context in ["dragon", "baron", "herald"] else "medium" if objective_context == "tower" else "low",
                        # 🟡 Economy at death
                        "gold_diff_at_death": economy_data["gold_diff"],
                        "xp_diff_at_death": economy_data["xp_diff"],
                        "gold_at_death": economy_data["gold_at_death"],
                        "xp_at_death": economy_data["xp_at_death"],
                        "economic_state": "ahead" if economy_data["gold_diff"] > 500 else "behind" if economy_data["gold_diff"] < -500 else "even",
                        "data_type": "event"
                    })

                elif event.get("type") == "ITEM_PURCHASED" and event.get("participantId") == participantId:
                    # Purchase event
                    item_id = event.get("itemId", 0)
                    minute = event.get("timestamp", 0) // 60000

                    events.append({
                        "match_id": match_stats["match_id"],
                        "event_type": "purchase",
                        "timestamp": format_time_mmss(event.get("timestamp")),
                        "timestamp_ms": event.get("timestamp", 0),
                        "minute": minute,
                        "participant_champion": participant_champions.get(participantId, "Unknown"),
                        "participant_id": participantId,
                        "item_id": item_id,
                        "is_mythic": item_id in [6601, 6617, 6630, 6632, 6653, 6655, 6656, 6662, 6664, 6665, 6667, 6670, 6671, 6672, 6673, 6675, 6676, 6691, 6692, 6693, 6694, 6695, 6696],
                        "is_legendary": item_id in [3001, 3003, 3004, 3006, 3009, 3020, 3026, 3031, 3033, 3036, 3040, 3046, 3047, 3050, 3053, 3065, 3068, 3071, 3072, 3074, 3075, 3078, 3083, 3085, 3087, 3089, 3091, 3094, 3095, 3100, 3102, 3107, 3109, 3110, 3115, 3116, 3118, 3119, 3121, 3124, 3135, 3139, 3142, 3143, 3146, 3151, 3152, 3153, 3156, 3157, 3158, 3161, 3165, 3181, 3190, 3193, 3194, 3222, 3285, 3504],
                        "data_type": "event"
                    })

    # Advanced behavioral analysis
    death_analysis = analyze_death_patterns(events)
    back_analysis = analyze_back_timing(events)

    # NUEVO: Advanced LLM coaching analysis
    team_context = analyze_team_context(target, participants, ally_team_id)
    situational_analysis = analyze_situational_performance(target, participants, ally_team_id, timeline_json)
    champion_context = analyze_champion_context(target, team_compositions)

    # Merge all advanced metrics
    match_stats.update(death_analysis)
    match_stats.update(back_analysis)
    match_stats.update(team_context)
    match_stats.update(situational_analysis)
    match_stats.update(champion_context)

    # Spell efficiency (placeholder - would need more timeline data)
    match_stats["spell_efficiency"] = round(match_stats["kills"] / max(match_stats["deaths"] + 1, 1), 2)

    # Gank success rate (simplified estimation)
    jungle_events = [e for e in events if e.get("event_type") == "death"]
    total_ganks = len(jungle_events) + match_stats["kills"] + match_stats["assists"]
    successful_ganks = match_stats["kills"] + match_stats["assists"]
    match_stats["gank_success_rate"] = round((successful_ganks / max(total_ganks, 1)) * 100, 1)

    # Objective contest rate (simplified)
    match_stats["objective_contest_rate"] = round(match_stats["damage_dealt"] / max(match_stats["gold_earned"], 1) * 1000, 1)

    return match_stats, events, cs_timeline, gold_timeline


def analyze_session_trends(results):
    """Analyze trends across multiple matches in a session."""
    if len(results) < 3:
        return {"kda_trend": 0, "deaths_trend": 0, "cs_trend": 0, "performance_consistency": 1.0, "session_tilt_indicator": 0}

    # Extract recent matches (last 10 or all if less)
    recent_matches = results[-10:]

    # Calculate trends using simple linear regression approach
    n = len(recent_matches)
    x_values = list(range(n))

    # KDA trend
    kda_values = [m.get("kda", 0) for m in recent_matches]
    kda_trend = sum((i - (n-1)/2) * (kda - mean(kda_values)) for i, kda in enumerate(kda_values))
    kda_trend = kda_trend / sum((i - (n-1)/2)**2 for i in range(n)) if n > 1 else 0

    # Deaths trend
    deaths_values = [m.get("deaths", 0) for m in recent_matches]
    deaths_trend = sum((i - (n-1)/2) * (deaths - mean(deaths_values)) for i, deaths in enumerate(deaths_values))
    deaths_trend = deaths_trend / sum((i - (n-1)/2)**2 for i in range(n)) if n > 1 else 0

    # CS trend
    cs_values = [m.get("cs_per_min", 0) for m in recent_matches]
    cs_trend = sum((i - (n-1)/2) * (cs - mean(cs_values)) for i, cs in enumerate(cs_values))
    cs_trend = cs_trend / sum((i - (n-1)/2)**2 for i in range(n)) if n > 1 else 0

    # Performance consistency (coefficient of variation)
    kda_std = (sum((kda - mean(kda_values))**2 for kda in kda_values) / n)**0.5
    performance_consistency = 1 - (kda_std / max(mean(kda_values), 0.1))

    # Session tilt indicator (based on recent performance drop)
    if len(recent_matches) >= 5:
        recent_half = recent_matches[-3:]
        early_half = recent_matches[:3]
        recent_avg_kda = mean([m.get("kda", 0) for m in recent_half])
        early_avg_kda = mean([m.get("kda", 0) for m in early_half])
        session_tilt_indicator = 1 if recent_avg_kda < early_avg_kda * 0.7 else 0
    else:
        session_tilt_indicator = 0

    return {
        "kda_trend": round(kda_trend, 2),
        "deaths_trend": round(deaths_trend, 2),
        "cs_trend": round(cs_trend, 2),
        "performance_consistency": round(max(0, min(1, performance_consistency)), 2),
        "session_tilt_indicator": session_tilt_indicator
    }


def analyze_champion_performance(results):
    """Analyze performance by champion to identify comfort picks."""
    champion_stats = {}

    for match in results:
        champion = match.get("champion", "Unknown")
        if champion not in champion_stats:
            champion_stats[champion] = {
                "matches": 0,
                "total_kda": 0,
                "total_deaths": 0,
                "wins": 0
            }

        stats = champion_stats[champion]
        stats["matches"] += 1
        stats["total_kda"] += match.get("kda", 0)
        stats["total_deaths"] += match.get("deaths", 0)
        stats["wins"] += 1 if match.get("match_win", False) else 0

    # Calculate comfort scores
    for champion, stats in champion_stats.items():
        avg_kda = stats["total_kda"] / stats["matches"]
        winrate = stats["wins"] / stats["matches"]
        avg_deaths = stats["total_deaths"] / stats["matches"]

        # Comfort score combines KDA, winrate, and consistency (lower deaths)
        comfort_score = (avg_kda * 0.4 + winrate * 0.4 + max(0, (8 - avg_deaths) / 8) * 0.2)
        stats["comfort_score"] = round(comfort_score, 3)

    return champion_stats


def get_objective_context(x, y, minute, timeline_frames):
    """
    Determine if death occurred near important objectives.

    Returns context like 'dragon', 'baron', 'herald', 'tower', or 'none'
    """
    # Define objective positions (approximate Summoner's Rift coordinates)
    objectives = {
        'dragon': (9866, 4414, 1000),  # Dragon pit with 1000 unit radius
        'baron': (5007, 10471, 1200),   # Baron pit with 1200 unit radius
        'herald': (5007, 10471, 1200),  # Same as baron but pre-20min
        'bot_tower_t1': (10504, 1029, 800),
        'bot_tower_t2': (13604, 1526, 800),
        'top_tower_t1': (4318, 13875, 800),
        'top_tower_t2': (1748, 13052, 800),
        'mid_tower_t1': (5846, 6396, 800),
        'mid_tower_t2': (8955, 8510, 800),
    }

    # Check proximity to objectives
    for obj_name, (obj_x, obj_y, radius) in objectives.items():
        distance = ((x - obj_x) ** 2 + (y - obj_y) ** 2) ** 0.5

        if distance <= radius:
            # Special handling for herald vs baron
            if obj_name in ['baron', 'herald']:
                return 'herald' if minute < 20 else 'baron'
            elif 'tower' in obj_name:
                return 'tower'
            else:
                return obj_name

    # Check if near jungle objectives by looking at recent timeline events
    if timeline_frames:
        # Look for objective events in nearby timeframe (±60 seconds)
        target_timestamp = minute * 60 * 1000

        for frame in timeline_frames:
            frame_time = frame.get('timestamp', 0)
            if abs(frame_time - target_timestamp) <= 60000:  # Within 1 minute
                for event in frame.get('events', []):
                    event_type = event.get('type', '')
                    if event_type in ['ELITE_MONSTER_KILL', 'BUILDING_KILL', 'TURRET_PLATE_DESTROYED']:
                        # If there was an objective event nearby in time, mark as objective context
                        return 'objective_fight'

    return 'none'


def calculate_gold_xp_at_death(participant_id, death_timestamp, timeline_frames):
    """Calculate gold and XP difference at the moment of death."""
    target_frame = None

    # Find the frame closest to death timestamp
    for frame in timeline_frames:
        frame_time = frame.get('timestamp', 0)
        if frame_time <= death_timestamp:
            target_frame = frame
        else:
            break

    if not target_frame:
        return {'gold_diff': 0, 'xp_diff': 0, 'gold_at_death': 0, 'xp_at_death': 0}

    participant_frames = target_frame.get('participantFrames', {})

    if str(participant_id) not in participant_frames:
        return {'gold_diff': 0, 'xp_diff': 0, 'gold_at_death': 0, 'xp_at_death': 0}

    player_frame = participant_frames[str(participant_id)]
    player_gold = player_frame.get('totalGold', 0)
    player_xp = player_frame.get('xp', 0)

    # Calculate team averages (excluding the player)
    ally_golds = []
    ally_xps = []
    enemy_golds = []
    enemy_xps = []

    # We need team info - for now, assume participants 1-5 are team 1, 6-10 are team 2
    player_team = 1 if participant_id <= 5 else 2

    for pid, pframe in participant_frames.items():
        pid_int = int(pid)
        if pid_int == participant_id:
            continue

        p_gold = pframe.get('totalGold', 0)
        p_xp = pframe.get('xp', 0)

        if (pid_int <= 5 and player_team == 1) or (pid_int > 5 and player_team == 2):
            # Same team
            ally_golds.append(p_gold)
            ally_xps.append(p_xp)
        else:
            # Enemy team
            enemy_golds.append(p_gold)
            enemy_xps.append(p_xp)

    avg_ally_gold = sum(ally_golds) / len(ally_golds) if ally_golds else 0
    avg_enemy_gold = sum(enemy_golds) / len(enemy_golds) if enemy_golds else 0
    avg_ally_xp = sum(ally_xps) / len(ally_xps) if ally_xps else 0
    avg_enemy_xp = sum(enemy_xps) / len(enemy_xps) if enemy_xps else 0

    # Calculate differences
    gold_diff_vs_enemies = player_gold - avg_enemy_gold
    xp_diff_vs_enemies = player_xp - avg_enemy_xp

    return {
        'gold_diff': round(gold_diff_vs_enemies, 0),
        'xp_diff': round(xp_diff_vs_enemies, 0),
        'gold_at_death': player_gold,
        'xp_at_death': player_xp
    }


def analyze_death_cadence(death_events):
    """Detect death cadence patterns that indicate tilt."""
    if len(death_events) < 2:
        return {'tilt_deaths': 0, 'max_death_streak': 0, 'avg_time_between_deaths': 0}

    # Sort deaths by timestamp
    sorted_deaths = sorted(death_events, key=lambda d: d.get('timestamp_ms', 0))

    tilt_deaths = 0
    max_streak = 0
    current_streak = 1
    time_diffs = []

    for i in range(1, len(sorted_deaths)):
        prev_death = sorted_deaths[i-1]
        curr_death = sorted_deaths[i]

        time_diff = (curr_death.get('timestamp_ms', 0) - prev_death.get('timestamp_ms', 0)) / 1000
        time_diffs.append(time_diff)

        # If deaths are within 120 seconds, it's a potential tilt indicator
        if time_diff <= 120:  # 2 minutes
            tilt_deaths += 1
            current_streak += 1
        else:
            max_streak = max(max_streak, current_streak)
            current_streak = 1

    max_streak = max(max_streak, current_streak)
    avg_time_between = sum(time_diffs) / len(time_diffs) if time_diffs else 0

    return {
        'tilt_deaths': tilt_deaths,
        'max_death_streak': max_streak,
        'avg_time_between_deaths': round(avg_time_between, 1)
    }


def analyze_death_heatmap_data(all_events, timeline_frames=None):
    """
    Analyze death events to generate heatmap data and death pattern insights.

    Args:
        all_events: List of all events from analyze_match results

    Returns:
        Dict with death analysis, heatmap coordinates, and patterns
    """
    death_events = [e for e in all_events if e.get("event_type") == "death"]

    if not death_events:
        return {
            "total_deaths": 0,
            "solo_deaths": 0,
            "teamfight_deaths": 0,
            "death_locations": [],
            "death_timeline": [],
            "most_dangerous_areas": [],
            "death_patterns": {}
        }

    # Basic statistics
    solo_deaths = sum(1 for d in death_events if d.get("is_solo_death", False))
    teamfight_deaths = len(death_events) - solo_deaths

    # Death locations for heatmap
    death_locations = []
    for death in death_events:
        death_locations.append({
            "x": death.get("position_x", 0),
            "y": death.get("position_y", 0),
            "minute": death.get("minute", 0),
            "context": death.get("death_context", "unknown"),
            "killer": death.get("killer_champion", "Unknown")
        })

    # Death timeline analysis
    death_timeline = []
    for death in death_events:
        death_timeline.append({
            "minute": death.get("minute", 0),
            "timestamp": death.get("timestamp", "00:00"),
            "killer": death.get("killer_champion", "Unknown"),
            "context": death.get("death_context", "unknown"),
            "assistants": death.get("assistants_count", 0),
            "coordinates": f"({death.get('position_x', 0)}, {death.get('position_y', 0)})"
        })

    # Most dangerous areas (group deaths by similar coordinates)
    area_deaths = {}
    for death in death_events:
        # Group by 1000-unit grid areas for analysis
        area_x = (death.get("position_x", 0) // 1000) * 1000
        area_y = (death.get("position_y", 0) // 1000) * 1000
        area_key = f"{area_x},{area_y}"

        if area_key not in area_deaths:
            area_deaths[area_key] = {
                "count": 0,
                "area_center": (area_x, area_y),
                "deaths": []
            }

        area_deaths[area_key]["count"] += 1
        area_deaths[area_key]["deaths"].append(death)

    # Sort areas by death count
    dangerous_areas = sorted(area_deaths.values(), key=lambda x: x["count"], reverse=True)[:5]

    # Death patterns analysis
    killer_stats = {}
    for death in death_events:
        killer = death.get("killer_champion", "Unknown")
        if killer not in killer_stats:
            killer_stats[killer] = {"count": 0, "solo": 0, "teamfight": 0}

        killer_stats[killer]["count"] += 1
        if death.get("is_solo_death", False):
            killer_stats[killer]["solo"] += 1
        else:
            killer_stats[killer]["teamfight"] += 1

    # Time-based death patterns
    early_deaths = sum(1 for d in death_events if d.get("minute", 0) < 15)
    mid_deaths = sum(1 for d in death_events if 15 <= d.get("minute", 0) < 25)
    late_deaths = sum(1 for d in death_events if d.get("minute", 0) >= 25)

    # 🔴 CRUCIAL: Objective context analysis
    objective_deaths = {}
    economic_analysis = {"ahead": 0, "behind": 0, "even": 0}

    for death in death_events:
        # Objective context
        obj_context = death.get("near_objective", "none")
        if obj_context not in objective_deaths:
            objective_deaths[obj_context] = 0
        objective_deaths[obj_context] += 1

        # Economic state analysis
        econ_state = death.get("economic_state", "even")
        if econ_state in economic_analysis:
            economic_analysis[econ_state] += 1

    # 🟣 Tilt detection analysis
    tilt_analysis = analyze_death_cadence(death_events)

    # Calculate time alive between deaths
    time_alive_analysis = {}
    if len(death_events) >= 2:
        sorted_deaths = sorted(death_events, key=lambda d: d.get('timestamp_ms', 0))
        respawn_times = []

        for i in range(1, len(sorted_deaths)):
            prev_death = sorted_deaths[i-1]
            curr_death = sorted_deaths[i]

            # Calculate time alive (rough estimate: death timer ~30s + time between deaths)
            time_between = (curr_death.get('timestamp_ms', 0) - prev_death.get('timestamp_ms', 0)) / 1000
            time_alive = max(0, time_between - 30)  # Subtract estimated respawn time
            respawn_times.append(time_alive)

        time_alive_analysis = {
            "avg_time_alive": round(sum(respawn_times) / len(respawn_times), 1) if respawn_times else 0,
            "min_time_alive": min(respawn_times) if respawn_times else 0,
            "max_time_alive": max(respawn_times) if respawn_times else 0
        }
    else:
        time_alive_analysis = {"avg_time_alive": 0, "min_time_alive": 0, "max_time_alive": 0}

    # High-value insights for coaching
    coaching_insights = {
        "objective_death_rate": round((sum(objective_deaths.get(obj, 0) for obj in ["dragon", "baron", "herald", "tower"]) / len(death_events)) * 100, 1) if death_events else 0,
        "deaths_when_ahead": economic_analysis["ahead"],
        "deaths_when_behind": economic_analysis["behind"],
        "throws_potential": economic_analysis["ahead"],  # Deaths when ahead = potential throws
        "desperation_deaths": economic_analysis["behind"],  # Deaths when behind = desperation plays
    }

    return {
        "total_deaths": len(death_events),
        "solo_deaths": solo_deaths,
        "teamfight_deaths": teamfight_deaths,
        "solo_death_percentage": round((solo_deaths / len(death_events)) * 100, 1) if death_events else 0,
        "death_locations": death_locations,
        "death_timeline": death_timeline,
        "most_dangerous_areas": dangerous_areas,
        "killer_stats": killer_stats,

        # 🔴 CRUCIAL: Objective analysis
        "objective_context": objective_deaths,
        "coaching_insights": coaching_insights,

        # 🟡 Economic analysis
        "economic_analysis": economic_analysis,

        # 🟣 Tilt detection
        "tilt_analysis": tilt_analysis,
        "time_alive_analysis": time_alive_analysis,

        "death_patterns": {
            "early_game_deaths": early_deaths,
            "mid_game_deaths": mid_deaths,
            "late_game_deaths": late_deaths,
            "most_common_killer": max(killer_stats.keys(), key=lambda k: killer_stats[k]["count"]) if killer_stats else "None",
            "most_dangerous_objective": max(objective_deaths.keys(), key=lambda k: objective_deaths[k]) if objective_deaths else "none"
        }
    }