"""
i18n.py
=======
Internationalization support for Clinical Pathway Miner.
Provides gettext-style string translation.

Usage:
    from i18n import get_text, set_locale, get_locale

    # Set locale (default: 'zh')
    set_locale('en')

    # Get translated string
    text = get_text('stage_1')
"""

import json
import os
from pathlib import Path
from typing import Dict, Optional

# Global locale state
_current_locale: str = 'zh'
_locale_data: Dict[str, str] = {}


def _load_locale(locale: str) -> Dict[str, str]:
    """Load locale data from JSON file."""
    # Try to find i18n directory relative to this file
    current_file = Path(__file__).resolve()
    i18n_dir = current_file.parent.parent / 'i18n'

    locale_file = i18n_dir / f'{locale}.json'

    if not locale_file.exists():
        # Fallback: try current working directory
        i18n_dir = Path.cwd() / 'i18n'
        locale_file = i18n_dir / f'{locale}.json'

    if not locale_file.exists():
        # Return empty dict if file not found
        return {}

    with open(locale_file, 'r', encoding='utf-8') as f:
        return json.load(f)


def set_locale(locale: str) -> None:
    """
    Set the current locale for translations.

    Args:
        locale: Locale code ('zh' for Chinese, 'en' for English)
    """
    global _current_locale, _locale_data

    if locale not in ('zh', 'en'):
        locale = 'zh'

    _current_locale = locale
    _locale_data = _load_locale(locale)


def get_locale() -> str:
    """Get the current locale code."""
    return _current_locale


def get_text(key: str, default: Optional[str] = None) -> str:
    """
    Get translated text for the given key.

    Args:
        key: Translation key
        default: Default text if key not found (returns key if None)

    Returns:
        Translated text or default/key
    """
    if not _locale_data:
        set_locale(_current_locale)

    text = _locale_data.get(key)

    if text is None:
        return default if default is not None else key

    return text


def get_text_with_params(key: str, params: Dict[str, str], default: Optional[str] = None) -> str:
    """
    Get translated text with parameter substitution.

    Args:
        key: Translation key
        params: Dictionary of parameters to substitute
        default: Default text if key not found

    Returns:
        Translated text with parameters substituted
    """
    text = get_text(key, default)

    for param_key, param_value in params.items():
        placeholder = f'{{{param_key}}}'
        text = text.replace(placeholder, str(param_value))

    return text


# Initialize with default locale
set_locale('zh')