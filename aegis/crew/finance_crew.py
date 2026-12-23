"""Phase 4: the Aegis multi-agent finance crew (CrewAI).

Pipeline: financial_analyst -> risk_critic -> notifier (sequential).
This replaces the single Phase-1 `find_leaks()` call with a collaborating team,
where the Phase-1 detectors are exposed as tools (see aegis/crew/tools.py).
"""
from __future__ import annotations

# Telemetry is disabled in aegis/crew/__init__.py, which runs before this import.
from crewai import LLM, Agent, Crew, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task
from pydantic import BaseModel, Field

from aegis.config import CREW_MODEL, LLM_API_KEY, LLM_BASE_URL
from aegis.crew.guardrails import savings_total_guardrail
from aegis.crew.tools import query_transactions, scan_transactions, send_notification


class CrewFinding(BaseModel):
    title: str
    detail: str
    monthly_impact: float = Field(default=0.0)
    evidence: list[str] = Field(default_factory=list)


class FindingsReport(BaseModel):
    findings: list[CrewFinding]


def crew_llm() -> LLM:
    """The model every agent uses — from config (AEGIS_CREW_MODEL), never hardcoded YAML.

    With AEGIS_LLM_BASE_URL set, the crew talks to that OpenAI-compatible endpoint
    (e.g. a local Ollama model), matching the rest of Aegis.
    """
    if LLM_BASE_URL:
        return LLM(model=CREW_MODEL, base_url=LLM_BASE_URL, api_key=LLM_API_KEY or "local")
    return LLM(model=CREW_MODEL)


@CrewBase
class FinanceCrew:
    """Aegis finance crew: analyst -> critic -> notifier."""

    agents: list[BaseAgent]
    tasks: list[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def financial_analyst(self) -> Agent:
        return Agent(
            config=self.agents_config["financial_analyst"],  # type: ignore[index]
            tools=[scan_transactions, query_transactions],
            llm=crew_llm(),
            verbose=True,
        )

    @agent
    def risk_critic(self) -> Agent:
        return Agent(
            config=self.agents_config["risk_critic"],  # type: ignore[index]
            tools=[query_transactions],
            llm=crew_llm(),
            verbose=True,
        )

    @agent
    def notifier(self) -> Agent:
        return Agent(
            config=self.agents_config["notifier"],  # type: ignore[index]
            tools=[send_notification],
            llm=crew_llm(),
            verbose=True,
        )

    @task
    def analyze_finances(self) -> Task:
        return Task(
            config=self.tasks_config["analyze_finances"],  # type: ignore[index]
            output_pydantic=FindingsReport,
        )

    @task
    def review_findings(self) -> Task:
        return Task(
            config=self.tasks_config["review_findings"],  # type: ignore[index]
            output_pydantic=FindingsReport,
        )

    @task
    def notify_user(self) -> Task:
        return Task(
            config=self.tasks_config["notify_user"],  # type: ignore[index]
            guardrail=savings_total_guardrail,
            guardrail_max_retries=3,
        )

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            # No cross-run memory: this is a one-shot pipeline over the current data. With memory on,
            # agents recalled findings and totals from earlier runs (including runs on live data)
            # into later ones, e.g. a sample-data demo quoting a real duplicate charge.
            memory=False,
            verbose=True,
        )
