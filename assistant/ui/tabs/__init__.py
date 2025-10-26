"""Tab implementations for the Harman desktop UI."""
from __future__ import annotations

from .dashboard import DashboardTab
from .features import FeaturesTab
from .premium import PremiumTab
from .system_controls import SystemControlsTab
from .design_studio import DesignStudioTab
from .learning_memory import LearningMemoryTab
from .settings_tab import SettingsTab
from .web_tools import WebToolsTab

__all__ = [
    "DashboardTab",
    "FeaturesTab",
    "PremiumTab",
    "SystemControlsTab",
    "DesignStudioTab",
    "LearningMemoryTab",
    "SettingsTab",
    "WebToolsTab",
]
