"""CrossCheck: model-agnostic, multi-agent verification of AI-written code."""
from .config import Config, load_config
from .orchestrator import Verification, crosscheck
from .task import Task, load_task

__all__ = ["Config", "load_config", "crosscheck", "Verification", "Task", "load_task"]
__version__ = "0.1.0"
