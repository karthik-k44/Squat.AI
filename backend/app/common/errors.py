"""Errors whose message is written for the user and safe to show as is."""


class AppError(Exception):
    """Base class for expected problems."""


class VideoValidationError(AppError):
    """The uploaded video cannot be read or breaks a limit."""


class PoseDependencyError(AppError):
    """The pose model or its library is not available."""


class SkillError(AppError):
    """The skill file cannot be used; the message says what to fix."""
