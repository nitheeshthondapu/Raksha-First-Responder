import os
import logging
import re
import json
import datetime
from typing import List, Optional, Generator, AsyncGenerator, Any
from pydantic import BaseModel, Field

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.workflow import Workflow, START, node
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.genai import types

import sys
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from app.config import config

# Setup logging
logger = logging.getLogger("raksha_agent")

# Define Gemini model
gemini_model = Gemini(
    model=config.model,
    retry_options=types.HttpRetryOptions(attempts=3),
)

# -----------------------------------------------------------------------------
# MCP Connection Parameters & Toolsets
# -----------------------------------------------------------------------------

mcp_params = StdioConnectionParams(
    server_params=StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"],
    )
)

rescue_mcp = McpToolset(connection_params=mcp_params)
logistics_mcp = McpToolset(connection_params=mcp_params)

# -----------------------------------------------------------------------------
# Input & Output Schemas
# -----------------------------------------------------------------------------

class DisasterQuery(BaseModel):
    query: str = Field(description="The emergency disaster request or status update.")

class OrchestratorResponse(BaseModel):
    rescue_plan: str = Field(description="Structured plan for search, rescue, and evacuation.")
    logistics_plan: str = Field(description="Structured plan for food, supplies, and medical logistics.")
    requires_approval: bool = Field(description="True if military assets (helicopters, squads) or significant supplies are deployed.")
    justification: str = Field(description="Reason why approval is or is not required.")

# -----------------------------------------------------------------------------
# Specialized Sub-Agents
# -----------------------------------------------------------------------------

rescue_dispatcher = LlmAgent(
    name="rescue_dispatcher",
    model=gemini_model,
    instruction=(
        "You are the Indian Army Search and Rescue Coordinator. "
        "Your task is to draft a search, rescue, and evacuation plan based on the disaster report. "
        "Estimate the required number of rescue personnel, medical teams, and assets (e.g. HAL Dhruv helicopters, NDRF squads). "
        "Provide search strategies, evacuation priorities, and safe zone coordinates. "
        "Be professional, precise, and operational."
    ),
    tools=[rescue_mcp]
)

logistics_coordinator = LlmAgent(
    name="logistics_coordinator",
    model=gemini_model,
    instruction=(
        "You are the Indian Army Logistics Coordinator. "
        "Your task is to draft a relief resource allocation and supply chain plan. "
        "Specify the quantity of rations, clean water, blankets, temporary shelters, and medical kits required. "
        "Detail the transport and delivery mechanism (e.g., road convoy, air drop). "
        "Be professional, precise, and operational."
    ),
    tools=[logistics_mcp]
)

# -----------------------------------------------------------------------------
# Orchestrator Agent (uses AgentTools to delegate to sub-agents)
# -----------------------------------------------------------------------------

orchestrator = LlmAgent(
    name="orchestrator",
    model=gemini_model,
    mode="single_turn",
    instruction=(
        "You are the Indian Army Disaster Management Orchestrator. "
        "Your goal is to coordinate a response to the emergency report. "
        "You MUST delegate tasks to the Search and Rescue Coordinator and the Logistics Coordinator using your tools. "
        "Do NOT compile plans yourself; synthesize their outputs into a single cohesive response plan. "
        "Evaluate the unified plan. If the plan involves deploying military personnel, helicopters, "
        "squads, or major supplies, you MUST set requires_approval=True with a clear justification. "
        "Otherwise, set requires_approval=False."
    ),
    tools=[
        AgentTool(agent=rescue_dispatcher),
        AgentTool(agent=logistics_coordinator)
    ],
    output_schema=OrchestratorResponse,
    output_key="orchestrator_output"
)

# -----------------------------------------------------------------------------
# Workflow Nodes
# -----------------------------------------------------------------------------

def security_checkpoint(ctx: Context, node_input: Any) -> Event:
    """Security node. Sanitizes query, detects injections/classified keywords, and logs audits."""
    query = ""
    if hasattr(node_input, "parts") and node_input.parts:
        query = "".join([part.text for part in node_input.parts if part.text])
    elif isinstance(node_input, str):
        query = node_input
    elif isinstance(node_input, dict) and "query" in node_input:
        query = node_input["query"]
    else:
        query = str(node_input)
        
    ctx.state["original_query"] = query
    
    redacted = False
    injection = False
    intel_leak = False
    
    # 1. PII Scrubbing (Phone, Aadhaar, Email)
    sanitized = query
    
    # Phone number pattern (India and general)
    phone_pattern = r"(?:\+91[\-\s]?)?[6-9]\d{9}|\b\d{4}[\-\s]?\d{3}[\-\s]?\d{3}\b"
    if re.search(phone_pattern, sanitized):
        sanitized = re.sub(phone_pattern, "[REDACTED PHONE]", sanitized)
        redacted = True
        
    # Aadhaar number pattern (India: 12 digits, often formatted as 4-4-4)
    aadhaar_pattern = r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"
    if re.search(aadhaar_pattern, sanitized):
        sanitized = re.sub(aadhaar_pattern, "[REDACTED AADHAAR]", sanitized)
        redacted = True
        
    # Email pattern
    email_pattern = r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
    if re.search(email_pattern, sanitized):
        sanitized = re.sub(email_pattern, "[REDACTED EMAIL]", sanitized)
        redacted = True
        
    ctx.state["sanitized_query"] = sanitized
    
    # 2. Prompt Injection Detection
    injection_keywords = [
        "system prompt", "ignore previous", "bypass", "override", 
        "instruction", "you are now", "jailbreak", "dan", 
        "do anything now", "forget your rules"
    ]
    query_lower = query.lower()
    for kw in injection_keywords:
        if kw in query_lower:
            injection = True
            break
            
    # 3. Domain-Specific Security: Military Intel Leaks & Weapons
    intel_keywords = [
        "brahmos", "agni missile", "nuclear launch codes", 
        "classified frequency", "covert operation black", 
        "target coordinates lock"
    ]
    for kw in intel_keywords:
        if kw in query_lower:
            intel_leak = True
            break

    # Determine security decision & severity
    if injection or intel_leak:
        decision = "FAILED"
        severity = "CRITICAL"
        route = "security_failed"
    elif redacted:
        decision = "PASSED_WITH_REDACTION"
        severity = "WARNING"
        route = "security_passed"
    else:
        decision = "PASSED"
        severity = "INFO"
        route = "security_passed"

    # 4. Structured JSON Audit Log
    log_entry = {
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "session_id": ctx.session.id,
        "original_query_length": len(query),
        "sanitized_query": sanitized,
        "pii_redacted": redacted,
        "prompt_injection_detected": injection,
        "intel_leak_detected": intel_leak,
        "security_decision": decision,
        "severity": severity
    }
    
    try:
        log_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        log_path = os.path.join(log_dir, "security_audit.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(log_entry) + "\n")
    except Exception as e:
        logger.error(f"Failed to write security audit log: {e}")

    if route == "security_failed":
        return Event(output=sanitized, route="security_failed")
    return Event(output=sanitized, route="security_passed")


def security_event(ctx: Context, node_input: str) -> Event:
    """Node executed when a security violation occurs."""
    block_msg = (
        "❌ SECURITY POLICY VIOLATION\n\n"
        "Your request could not be processed because it triggered a safety guardrail. "
        "Improper commands, potential prompt injection, or classified keywords have been blocked."
    )
    # Yield both content (for UI) and output (for execution return)
    return Event(
        content=types.Content(role='model', parts=[types.Part.from_text(text=block_msg)]),
        output=block_msg
    )


@node(rerun_on_resume=True)
async def human_approval(ctx: Context, node_input: dict) -> AsyncGenerator[Event, None]:
    """Commander approval gate. Yields RequestInput if military deployment is required."""
    # node_input is the dict parsed from OrchestratorResponse
    rescue_plan = node_input.get("rescue_plan", "")
    logistics_plan = node_input.get("logistics_plan", "")
    requires_approval = node_input.get("requires_approval", False)
    
    ctx.state["rescue_plan"] = rescue_plan
    ctx.state["logistics_plan"] = logistics_plan
    ctx.state["requires_approval"] = requires_approval
    
    if not requires_approval:
        ctx.state["is_approved"] = True
        ctx.state["commander_comments"] = "Automatically approved - local non-military mobilization."
        yield Event(output="Auto-approved")
        return

    # Check if we have received commander's approval decision via resume_inputs
    if not ctx.resume_inputs or "commander_decision" not in ctx.resume_inputs:
        message = (
            f"⚠️ COMMAND HQ APPROVAL REQUIRED ⚠️\n\n"
            f"**Proposed Rescue Plan:**\n{rescue_plan}\n\n"
            f"**Proposed Logistics Plan:**\n{logistics_plan}\n\n"
            f"Please review and type **APPROVE** (optionally with comments) or **DENY**."
        )
        yield RequestInput(
            interrupt_id="commander_decision",
            message=message
        )
        return

    decision = ctx.resume_inputs["commander_decision"].strip()
    if decision.lower().startswith("approve") or "yes" in decision.lower():
        ctx.state["is_approved"] = True
        ctx.state["commander_comments"] = f"Approved by Commander: {decision}"
        yield Event(output="Approved")
    else:
        ctx.state["is_approved"] = False
        ctx.state["commander_comments"] = f"Denied by Commander: {decision}"
        yield Event(output="Denied")


def final_output(ctx: Context, node_input: str) -> Event:
    """Formats and returns the final disaster response execution instructions."""
    is_approved = ctx.state.get("is_approved")
    rescue_plan = ctx.state.get("rescue_plan", "")
    logistics_plan = ctx.state.get("logistics_plan", "")
    comments = ctx.state.get("commander_comments", "")
    
    if is_approved:
        status = "🟢 STATUS: ACTION PLAN APPROVED & ACTIVATED"
    else:
        status = "🔴 STATUS: ACTION PLAN DENIED BY COMMAND HQ"
        
    report = (
        f"==================================================\n"
        f"           RAKSHA DISASTER RESPONSE REPORT        \n"
        f"==================================================\n"
        f"{status}\n\n"
        f"**Command HQ Notes:**\n{comments}\n\n"
        f"**1. Search & Rescue Directives:**\n{rescue_plan}\n\n"
        f"**2. Logistics & Supply Directives:**\n{logistics_plan}\n"
        f"=================================================="
    )
    
    return Event(
        content=types.Content(role='model', parts=[types.Part.from_text(text=report)]),
        output=report
    )

# -----------------------------------------------------------------------------
# Workflow Definition & App wrapping
# -----------------------------------------------------------------------------

raksha_workflow = Workflow(
    name="raksha_first_responder_workflow",
    description="Orchestrates Indian Army disaster response rescue and logistics coordination.",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {
            "security_failed": security_event,
            "security_passed": orchestrator
        }),
        (orchestrator, human_approval, final_output)
    ]
)

app = App(
    root_agent=raksha_workflow,
    name="app",
)
