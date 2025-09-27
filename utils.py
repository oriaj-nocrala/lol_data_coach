#!/usr/bin/env python3
"""
utils.py
Utilities for logging, progress bars, and error handling.
"""

import logging
import sys
import time
from typing import Optional, Any


class ColoredFormatter(logging.Formatter):
    """Colored logging formatter."""

    COLORS = {
        'DEBUG': '\033[36m',    # Cyan
        'INFO': '\033[32m',     # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',    # Red
        'CRITICAL': '\033[35m', # Magenta
    }
    RESET = '\033[0m'
    BOLD = '\033[1m'

    def format(self, record):
        log_color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{log_color}{self.BOLD}{record.levelname}{self.RESET}"
        return super().format(record)


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Setup structured logging with colors."""
    logger = logging.getLogger("riot_stats")
    logger.setLevel(getattr(logging, level.upper()))

    # Remove existing handlers
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)

    formatter = ColoredFormatter(
        fmt='%(levelname)s │ %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


class ProgressBar:
    """Pacman/APT style progress bar with ETA and speed."""

    def __init__(self, total: int, desc: str = "", width: int = 50):
        self.total = total
        self.current = 0
        self.desc = desc
        self.width = width
        self.start_time = time.time()
        self.last_update = 0

        # Progress bar characters (pacman style)
        self.filled_char = "█"
        self.empty_char = "░"
        self.progress_char = "▓"

        # Concurrent processing tracking
        self.active_tasks = 0
        self.completed_tasks = 0
        self.failed_tasks = 0

        # Cache tracking
        self.cache_hits = 0
        self.api_calls = 0

    def update(self, n: int = 1, item_info: str = ""):
        """Update progress bar."""
        self.current = min(self.current + n, self.total)
        current_time = time.time()

        # Only update if enough time has passed (smoother display)
        if current_time - self.last_update < 0.1 and self.current < self.total:
            return

        self.last_update = current_time
        self._display(item_info)

    def set_active_tasks(self, count: int):
        """Set number of currently active concurrent tasks."""
        self.active_tasks = count

    def increment_completed(self):
        """Increment completed tasks counter."""
        self.completed_tasks += 1

    def increment_failed(self):
        """Increment failed tasks counter."""
        self.failed_tasks += 1

    def increment_cache_hit(self):
        """Increment cache hits counter."""
        self.cache_hits += 1

    def increment_api_call(self):
        """Increment API calls counter."""
        self.api_calls += 1

    def _display(self, item_info: str = ""):
        """Display the progress bar."""
        if self.total == 0:
            return

        percentage = self.current / self.total
        filled_length = int(self.width * percentage)

        # Create progress bar
        bar = ""
        for i in range(self.width):
            if i < filled_length:
                bar += self.filled_char
            elif i == filled_length and self.current < self.total:
                bar += self.progress_char  # Current position indicator
            else:
                bar += self.empty_char

        # Calculate stats
        elapsed_time = time.time() - self.start_time
        if self.current > 0 and elapsed_time > 0:
            speed = self.current / elapsed_time
            if speed > 0:
                eta_seconds = (self.total - self.current) / speed
                eta = self._format_time(eta_seconds)
            else:
                eta = "∞"
        else:
            speed = 0
            eta = "∞"

        # Format the line
        progress_text = f"\r\033[36m{self.desc}\033[0m │ "
        progress_text += f"\033[32m{bar}\033[0m │ "
        progress_text += f"\033[33m{self.current:3d}\033[0m/\033[33m{self.total}\033[0m "
        progress_text += f"(\033[36m{percentage*100:5.1f}%\033[0m) │ "
        progress_text += f"\033[35m{speed:4.1f}/s\033[0m │ "
        progress_text += f"ETA \033[34m{eta}\033[0m"

        # Show concurrent processing info
        if self.active_tasks > 0:
            progress_text += f" │ \033[93m⚡{self.active_tasks}\033[0m active"

        if self.failed_tasks > 0:
            progress_text += f" │ \033[31m✗{self.failed_tasks}\033[0m failed"

        # Show cache performance
        if self.cache_hits > 0 or self.api_calls > 0:
            total_data_requests = self.cache_hits + self.api_calls
            if total_data_requests > 0:
                cache_rate = (self.cache_hits / total_data_requests) * 100
                progress_text += f" │ \033[36m💾{cache_rate:.0f}%\033[0m cache"

        if item_info:
            progress_text += f" │ \033[37m{item_info}\033[0m"

        # Clear line and display
        sys.stdout.write('\033[K')  # Clear to end of line
        sys.stdout.write(progress_text)
        sys.stdout.flush()

        if self.current >= self.total:
            self._finish()

    def _finish(self):
        """Finish the progress bar."""
        elapsed = time.time() - self.start_time
        avg_speed = self.current / elapsed if elapsed > 0 else 0

        print(f"\n\033[32m✓\033[0m Completed {self.total} items in {self._format_time(elapsed)} "
              f"(avg: {avg_speed:.1f}/s)")

    def _format_time(self, seconds: float) -> str:
        """Format time duration."""
        if seconds < 60:
            return f"{seconds:4.1f}s"
        elif seconds < 3600:
            return f"{seconds/60:4.1f}m"
        else:
            return f"{seconds/3600:4.1f}h"


class RetryableError(Exception):
    """Exception that indicates operation should be retried."""
    pass


def retry_with_backoff(max_retries: int = 3, base_delay: float = 1.0,
                      max_delay: float = 60.0, backoff_factor: float = 2.0):
    """Decorator for retrying functions with exponential backoff."""
    def decorator(func):
        def wrapper(*args, **kwargs):
            logger = logging.getLogger("riot_stats")

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except RetryableError as e:
                    if attempt == max_retries:
                        logger.error(f"Failed after {max_retries} retries: {e}")
                        raise

                    delay = min(base_delay * (backoff_factor ** attempt), max_delay)
                    logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {delay:.1f}s...")
                    time.sleep(delay)
                except Exception as e:
                    # Non-retryable errors
                    logger.error(f"Non-retryable error in {func.__name__}: {e}")
                    raise

        return wrapper
    return decorator


def safe_divide(a: float, b: float, default: float = 0.0) -> float:
    """Safe division that handles division by zero."""
    return a / b if b != 0 else default


def safe_get(dictionary: dict, key: str, default: Any = None) -> Any:
    """Safe dictionary access with logging."""
    try:
        return dictionary.get(key, default)
    except (TypeError, AttributeError):
        logger = logging.getLogger("riot_stats")
        logger.warning(f"Invalid dictionary access for key '{key}': {type(dictionary)}")
        return default


def format_rank_display(rank_info: dict) -> str:
    """Format rank information for display."""
    tier = rank_info.get("tier", "UNKNOWN")
    rank = rank_info.get("rank", "")
    lp = rank_info.get("lp", 0)

    if tier == "UNKNOWN":
        return "UNK"
    elif tier == "UNRANKED":
        return "UR"
    else:
        return f"{tier[0]}{rank}"