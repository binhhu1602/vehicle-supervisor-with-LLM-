"""Service layer: run the LA-Light loop as a controllable, observable session.

The CLI scripts (`run_*.py`) keep their original behaviour; this package is the
entry point for the SmartLight backend (see README_DOAN.md, section 5.2).
"""

from la_light.service.config import LLMSettings, RunConfig, RunSummary

__all__ = ["LLMSettings", "RunConfig", "RunSummary"]
