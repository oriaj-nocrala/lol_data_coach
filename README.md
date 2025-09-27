# 🎮 LoL Data Coach

> **Professional League of Legends coaching analytics tool** with advanced death analysis, heatmap generation, and LLM-optimized insights.

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Riot API](https://img.shields.io/badge/Riot%20API-v5-red.svg)](https://developer.riotgames.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## 🌟 Features

### 🔴 **Crucial Death Analysis** (Pro-Level Coaching)
- **Heatmap Coordinates**: Exact (x,y) positions for death visualization
- **Objective Context**: Deaths near Dragon/Baron/Herald/Towers automatically detected
- **Economic State**: Gold/XP difference at moment of death (ahead/behind/even)
- **Killer Analysis**: Complete victim → killer → assistants tracking
- **Solo vs Teamfight**: Automatic classification with assistant count

### 🟡 **Macro Game Intelligence**
- **Throw Detection**: Identifies deaths when economically ahead (potential throws)
- **Desperation Analysis**: Deaths when behind (risky desperation plays)
- **Objective Priority**: High/Medium/Low classification for each death location
- **Timeline Analysis**: Early/Mid/Late game death distribution

### 🟣 **Tilt Detection System**
- **Death Cadence**: Identifies rapid consecutive deaths (< 2min = tilt indicator)
- **Death Streaks**: Maximum consecutive deaths in short timeframes
- **Time Alive**: Average survival time between deaths (low = poor map presence)
- **Session Trends**: Performance degradation detection across matches

### 🔵 **Advanced Coaching Metrics**
- **120+ metrics per match** including team context, champion synergy, pressure performance
- **LLM-optimized data structure** for AI coaching analysis
- **Champion Comfort Scoring** based on KDA, winrate, and consistency
- **Session Analysis** with performance trends and tilt indicators

## 🚀 Quick Start

### Prerequisites
```bash
# Python 3.8+ required
python --version

# Install dependencies
pip install aiohttp
```

### Installation
```bash
git clone https://github.com/oriaj-nocrala/lol_data_coach.git
cd lol_data_coach

# Get your Riot API key from https://developer.riotgames.com/
export RIOT_API_KEY="RGAPI-your-key-here"
```

### Basic Usage
```bash
# Analyze recent matches with comprehensive death analysis
python riot_stats.py \
  --summoner "PlayerName#TAG" \
  --platform la2 \
  --region americas \
  --count 20

# Generate PlayerName_complete_data.csv with all coaching data
```

## 📊 Data Output

### CSV Columns (120+ coaching metrics)
```
🔴 Death Analysis:
victim_champion, killer_champion, assistants_count, assistants_ids,
position_x, position_y, near_objective, objective_priority,
gold_diff_at_death, xp_diff_at_death, economic_state,
death_context, is_solo_death

🟡 Match Metrics:
champion, lane, kda, cs_per_min, gpm, dpm, vision_score,
kill_participation, damage_share, leadership_factor,
carry_potential, resilience_score, pressure_performance

🟣 Timeline Data:
cs_timeline (per minute), gold_timeline (per minute),
event timestamps, item_purchases, back_timing_analysis
```

### Coaching Insights Generated
```python
# Example output from analysis:
{
  "objective_death_rate": "12.5%",        # Deaths near objectives
  "throw_potential": 3,                    # Deaths when ahead (throws)
  "desperation_deaths": 6,                 # Deaths when behind
  "tilt_deaths": 9,                        # Deaths within 2min of each other
  "max_death_streak": 6,                   # Consecutive deaths
  "avg_time_alive": "91.9s",              # Survival time (low = poor presence)
  "economic_analysis": {
    "ahead": 3,    # 18.8% - Potential throws
    "behind": 6,   # 37.5% - Desperation plays
    "even": 7      # 43.8% - Neutral state
  }
}
```

## 📈 Heatmap Generation

Use the generated CSV data for heatmap visualization:

```python
import pandas as pd
import matplotlib.pyplot as plt

# Load death data
df = pd.read_csv('PlayerName_complete_data.csv')
deaths = df[df['event_type'] == 'death']

# Create heatmap
plt.figure(figsize=(12, 8))
scatter = plt.scatter(
    deaths['position_x'],
    deaths['position_y'],
    c=deaths['minute'],           # Color by game time
    s=deaths['assistants_count']*50 + 50,  # Size by teamfight intensity
    alpha=0.7,
    cmap='viridis'
)

# Highlight objective deaths
obj_deaths = deaths[deaths['near_objective'].isin(['dragon', 'baron', 'herald'])]
plt.scatter(obj_deaths['position_x'], obj_deaths['position_y'],
           s=200, c='red', marker='x', linewidths=3, label='Objective Deaths')

plt.colorbar(scatter, label='Game Time (minutes)')
plt.title('Death Heatmap - Coaching Analysis')
plt.xlabel('Map X Coordinate')
plt.ylabel('Map Y Coordinate')
plt.legend()
plt.show()
```

## 🏗️ Architecture

### Modular Design
```
riot_stats.py           # Main async orchestrator
├── riot_api.py          # Async API client with caching
├── match_analyzer.py    # Advanced coaching analytics (120+ metrics)
├── cache_manager.py     # Intelligent file-based cache
├── utils.py             # Progress bars and logging
└── data_exporter.py     # CSV consolidation
```

### Performance Features
- **Async Processing**: Concurrent API calls with intelligent rate limiting
- **Smart Caching**: 24-hour file cache with 75% performance improvement
- **Rate Limiting**: Respects Riot's 20 req/s, 100 req/2min limits
- **Progress Visualization**: Real-time progress bars with cache hit rates

## 🎯 Coaching Use Cases

### 🔴 **Death Pattern Analysis**
```bash
# Find deaths near objectives
grep "dragon\|baron\|herald" PlayerName_complete_data.csv

# Identify throw potential (deaths when ahead)
awk -F',' '$economic_state=="ahead" && $event_type=="death"' data.csv

# Detect tilt patterns (rapid deaths)
# Sort by timestamp and look for deaths within 120 seconds
```

### 🟡 **Macro Game Coaching**
- **12.5% objective death rate** → Need better objective timing
- **18.8% deaths when ahead** → Focus on closing games safely
- **37.5% deaths when behind** → Reduce desperation plays

### 🟣 **Mental State Monitoring**
- **Max death streak: 6** → Severe tilt detected, recommend breaks
- **91.9s avg time alive** → Poor map presence, work on positioning
- **9 tilt deaths** → Chain feeding pattern, mental reset needed

## 🔧 Configuration

### Region/Platform Codes
```python
REGIONS = {
    'americas': ['na1', 'br1', 'la1', 'la2'],
    'europe': ['euw1', 'eune1', 'tr1', 'ru'],
    'asia': ['kr', 'jp1'],
    'sea': ['oc1']
}
```

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

## 📄 License

This project is licensed under the MIT License.

## 🙏 Acknowledgments

- **Riot Games** for the comprehensive League of Legends API
- **League of Legends Community** for coaching insights and feedback
- **Async Python Community** for performance optimization patterns

---

**Built with ❤️ for the League of Legends coaching community**