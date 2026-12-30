from pydantic import BaseModel, Field


class BarSeed(BaseModel):
    """Where the user clicked the bar, as fractions of the first frame."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class AnalyzeRequest(BaseModel):
    bar_seed: BarSeed | None = None
