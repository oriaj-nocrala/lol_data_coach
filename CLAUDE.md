# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a League of Legends statistics analyzer that extracts detailed match data using the Riot Games API. The tool generates comprehensive CSV reports for coaching analysis, including events, timelines, and enemy comparisons.

## Core Architecture

The project uses a modular architecture with asynchronous processing:

- **riot_stats.py**: Main async application with concurrent match processing
- **riot_api.py**: Async Riot API client with intelligent rate limiting and connection pooling
- **match_analyzer.py**: Advanced coaching analysis algorithms (95+ metrics per match)
- **utils.py**: Logging, progress bars, error handling, and utility functions
- **data_exporter.py**: CSV generation for LLM coaching analysis

## Running the Application

### Prerequisites
- Python 3.8+
- `pip install requests aiohttp`
- Riot API key (get from https://developer.riotgames.com/)

### Basic Usage
```bash
export RIOT_API_KEY="RGAPI-your-key-here"
python riot_stats.py --summoner "PlayerName#TAG" --platform la2 --region americas --count 20
```

### Command Line Arguments
- `--summoner`: Riot ID in format "GameName#TagLine" (required)
- `--platform`: Platform code (e.g., la2, na1, euw1) (required)  
- `--region`: Regional endpoint (e.g., americas, europe, asia) (required)
- `--count`: Number of recent matches to analyze (default: 20)
- `--key`: API key (uses RIOT_API_KEY env var if not provided)

## Data Output

The script generates `{summoner}_complete_data.csv` with consolidated data:
- **Match stats**: KDA, CS, gold, damage metrics, objectives damage, kill participation
- **Enemy comparison**: Head-to-head stats vs same-role opponent  
- **Events**: Death/purchase timestamps with readable format (MM:SS)
- **Timelines**: Per-minute CS and gold progression

Data types are distinguished by the `data_type` column:
- `"event"` = death or item purchase
- `"cs_timeline"` = CS progression per minute
- `"gold_timeline"` = gold progression per minute

## Rate Limiting

The API implementation includes asynchronous processing with intelligent rate limiting:
- **Concurrent processing**: 8 matches processed simultaneously in batches
- **20 requests per second** (with 19 req/s buffer)
- **100 requests per 2 minutes** (with 95 req/2min buffer)
- **Progress visualization**: Real-time progress bars showing active tasks
- **Performance**: ~75% faster than original synchronous implementation

## Regional Endpoints

- **Platforms**: na1, euw1, eune1, kr, la1, la2, br1, oc1, ru, tr1, jp1
- **Regions**: americas (covers NA/BR/LAN/LAS), europe (covers EUW/EUNE/TR/RU), asia (covers KR/JP), sea (covers OCE)