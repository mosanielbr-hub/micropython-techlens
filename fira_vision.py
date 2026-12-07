"""Compatibility module for programs using the original FIRA-Vision import."""

from techlens import TechLens, TechLensError

FiraVision = TechLens
FiraVisionError = TechLensError

__all__ = ("FiraVision", "FiraVisionError", "TechLens", "TechLensError")
