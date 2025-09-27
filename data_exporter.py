#!/usr/bin/env python3
"""
data_exporter.py
CSV generation and data export utilities for League of Legends coaching analysis.
"""

import csv


def write_events_to_csv(all_data, filename):
    """
    Write consolidated data (events, timelines, match stats) to CSV.

    Args:
        all_data: List of dictionaries containing all data types
        filename: Output CSV filename
    """
    if not all_data:
        print(f"No data to write to {filename}")
        return

    # Get all unique keys for CSV headers
    all_keys = set()
    for item in all_data:
        all_keys.update(item.keys())

    all_keys = sorted(all_keys)

    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=all_keys)
        writer.writeheader()
        writer.writerows(all_data)

    print(f"Se ha generado el archivo de eventos: {filename}")