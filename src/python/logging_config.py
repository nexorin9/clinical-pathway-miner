"""
logging_config.py
================
日志记录框架配置模块。

功能：
1. 配置 Python logging（INFO 级别）
2. 控制台 + 文件双输出
3. 文件写入 logs/pipeline.log
4. 格式化：timestamp + level + message

用法示例:
    from src.python.logging_config import setup_logging, get_logger
    setup_logging()
    logger = get_logger(__name__)
    logger.info("开始处理事件日志")
"""

import logging
import os
import sys
from pathlib import Path
from typing import Optional


# 默认日志级别
DEFAULT_LEVEL = logging.INFO

# 支持从环境变量覆盖日志级别
_env_level = os.getenv('LOG_LEVEL', '').upper()
if _env_level:
    _level_map = {
        'DEBUG': logging.DEBUG,
        'INFO': logging.INFO,
        'WARNING': logging.WARNING,
        'ERROR': logging.ERROR,
        'CRITICAL': logging.CRITICAL
    }
    DEFAULT_LEVEL = _level_map.get(_env_level, DEFAULT_LEVEL)

# 默认日志格式
DEFAULT_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"

# 日期格式
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 日志文件路径
DEFAULT_LOG_DIR = "logs"
DEFAULT_LOG_FILE = "pipeline.log"


def setup_logging(
    level: int = DEFAULT_LEVEL,
    log_file: Optional[str] = None,
    log_dir: str = DEFAULT_LOG_DIR,
    format_string: Optional[str] = None
) -> logging.Logger:
    """
    配置日志记录器（控制台 + 文件双输出）

    Args:
        level: 日志级别（默认 INFO）
        log_file: 日志文件名（默认 pipeline.log）
        log_dir: 日志目录（默认 logs/）
        format_string: 日志格式字符串

    Returns:
        配置好的根日志记录器
    """
    if format_string is None:
        format_string = DEFAULT_FORMAT

    # 创建日志目录
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 确定日志文件路径
    if log_file is None:
        log_file = DEFAULT_LOG_FILE
    log_file_path = log_path / log_file

    # 获取根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # 避免重复添加 handler
    if root_logger.handlers:
        root_logger.handlers.clear()

    # 创建格式化器
    formatter = logging.Formatter(format_string, datefmt=DATE_FORMAT)

    # 控制台 handler（INFO 及以上）
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # 文件 handler（DEBUG 及以上，记录更详细）
    file_handler = logging.FileHandler(log_file_path, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    root_logger.info(f"日志系统初始化完成，日志文件: {log_file_path.resolve()}")

    return root_logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器

    Args:
        name: 日志记录器名称（通常使用 __name__）

    Returns:
        日志记录器实例
    """
    return logging.getLogger(name)


def get_log_file_path(log_dir: str = DEFAULT_LOG_DIR, log_file: str = DEFAULT_LOG_FILE) -> Path:
    """
    获取日志文件的绝对路径

    Args:
        log_dir: 日志目录
        log_file: 日志文件名

    Returns:
        日志文件的 Path 对象
    """
    return Path(log_dir) / log_file


class LoggerContext:
    """
    日志上下文管理器，用于临时设置日志级别或添加特殊 handler

    用法示例:
        with LoggerContext(logging.DEBUG):
            logger.debug("临时开启 DEBUG 模式")
    """

    def __init__(self, level: int):
        self.level = level
        self.original_level: Optional[int] = None

    def __enter__(self):
        root_logger = logging.getLogger()
        self.original_level = root_logger.level
        root_logger.setLevel(self.level)
        return root_logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        root_logger = logging.getLogger()
        if self.original_level is not None:
            root_logger.setLevel(self.original_level)
        return False


def log_entry_exit(logger: logging.Logger):
    """
    装饰器：自动记录函数入口和出口

    用法示例:
        @log_entry_exit(logger)
        def process_data():
            pass
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            logger.info(f"进入函数: {func.__name__}")
            try:
                result = func(*args, **kwargs)
                logger.info(f"退出函数: {func.__name__}")
                return result
            except Exception as e:
                logger.error(f"函数 {func.__name__} 执行异常: {e}")
                raise
        return wrapper
    return decorator
