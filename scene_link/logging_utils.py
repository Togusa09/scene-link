"""
Logging utilities for the SceneLink Blender add-on.
Provides color-coded console output and structured logging.
"""

import sys
from enum import Enum
from typing import Optional


class LogLevel(Enum):
    """Log level enumeration"""
    DEBUG = 0
    INFO = 1
    WARNING = 2
    ERROR = 3


class Logger:
    """Simple logger for the SceneLink add-on with console output"""
    
    # ANSI color codes for console output
    COLORS = {
        "RESET": "\033[0m",
        "BOLD": "\033[1m",
        "RED": "\033[91m",
        "GREEN": "\033[92m",
        "YELLOW": "\033[93m",
        "BLUE": "\033[94m",
        "CYAN": "\033[96m",
        "GRAY": "\033[90m",
    }
    
    def __init__(self, name: str = "SceneLink", level: LogLevel = LogLevel.INFO):
        """Initialize logger"""
        self.name = name
        self.level = level
        self.color_enabled = self._supports_color()
    
    @staticmethod
    def _supports_color() -> bool:
        """Check if terminal supports color codes"""
        # Simple check; most modern terminals support ANSI codes
        return True
    
    def _format_message(self, level: LogLevel, message: str) -> str:
        """Format a log message with color and prefix"""
        if not self.color_enabled:
            return f"[{self.name}] {message}"
        
        level_colors = {
            LogLevel.DEBUG: self.COLORS["GRAY"],
            LogLevel.INFO: self.COLORS["BLUE"],
            LogLevel.WARNING: self.COLORS["YELLOW"],
            LogLevel.ERROR: self.COLORS["RED"],
        }
        
        level_names = {
            LogLevel.DEBUG: "DEBUG",
            LogLevel.INFO: "INFO",
            LogLevel.WARNING: "WARN",
            LogLevel.ERROR: "ERROR",
        }
        
        color = level_colors.get(level, "")
        level_name = level_names.get(level, "LOG")
        reset = self.COLORS["RESET"]
        
        return f"{color}[{self.name}] {level_name}: {message}{reset}"
    
    def debug(self, message: str) -> None:
        """Log debug message"""
        if self.level.value <= LogLevel.DEBUG.value:
            print(self._format_message(LogLevel.DEBUG, message))
    
    def info(self, message: str) -> None:
        """Log info message"""
        if self.level.value <= LogLevel.INFO.value:
            print(self._format_message(LogLevel.INFO, message))
    
    def warning(self, message: str) -> None:
        """Log warning message"""
        if self.level.value <= LogLevel.WARNING.value:
            print(self._format_message(LogLevel.WARNING, message))
    
    def error(self, message: str) -> None:
        """Log error message"""
        if self.level.value <= LogLevel.ERROR.value:
            print(self._format_message(LogLevel.ERROR, message))


# Global logger instance
_logger: Optional[Logger] = None


def get_logger(name: str = "SceneLink") -> Logger:
    """Get or create the global logger instance"""
    global _logger
    if _logger is None:
        _logger = Logger(name, LogLevel.INFO)
    return _logger


def set_log_level(level: LogLevel) -> None:
    """Set the global logger's log level"""
    global _logger
    if _logger is None:
        _logger = Logger()
    _logger.level = level
