"""The three LLM stages.

Each is pinned to a Pydantic `output_type`, so shape is enforced at the
tool-call layer and a malformed response is retried by the SDK rather than
becoming this module's parsing problem.
"""

from __future__ import annotations

from agents import Agent, Runner

from .models import Plan, RepairPlan, TaskImplementation
from .prompts import (
    IMPLEMENTER_INSTRUCTIONS,
    PLANNER_INSTRUCTIONS,
    REVIEWER_INSTRUCTIONS,
)

planner_agent: Agent = Agent(
    name="Implementation Planner",
    instructions=PLANNER_INSTRUCTIONS,
    output_type=Plan,
)

implementer_agent: Agent = Agent(
    name="Task Implementer",
    instructions=IMPLEMENTER_INSTRUCTIONS,
    output_type=TaskImplementation,
)

reviewer_agent: Agent = Agent(
    name="Validation Repair Reviewer",
    instructions=REVIEWER_INSTRUCTIONS,
    output_type=RepairPlan,
)

ALL_AGENTS: tuple[Agent, ...] = (planner_agent, implementer_agent, reviewer_agent)


def configure_model(model: str | None) -> None:
    """Point every stage at one model. Falls back to the SDK/env default."""
    if not model:
        return
    for agent in ALL_AGENTS:
        agent.model = model


def run_planner(prompt: str) -> Plan:
    return Runner.run_sync(planner_agent, prompt).final_output


def run_implementer(prompt: str) -> TaskImplementation:
    return Runner.run_sync(implementer_agent, prompt).final_output


def run_reviewer(prompt: str) -> RepairPlan:
    return Runner.run_sync(reviewer_agent, prompt).final_output
