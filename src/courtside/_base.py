"""Shared base model for the courtside data models."""

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    # extra="forbid" so a typo'd key fails instead of being dropped
    model_config = ConfigDict(extra="forbid")
