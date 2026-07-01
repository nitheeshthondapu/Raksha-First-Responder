# Submission Write-Up: Raksha First Responder

## Problem Statement
When natural disasters (such as landslides, cloudbursts, and flash floods) strike rugged and remote regions in India (like Ladakh, Jammu & Kashmir, or Uttarakhand), coordinating immediate relief is a massive operational challenge. Emergency response teams (Indian Army search-and-rescue columns, the National Disaster Response Force (NDRF), and local authorities) must synchronize quickly. 

Decisions regarding:
1. **Active search-and-rescue (SAR)** deployments (e.g. sending specialized mountain rescue columns or mobilizing high-altitude helicopters like HAL Dhruv).
2. **Logistics supply chains** (e.g. allocating tents, rations, water, and fuel from surrounding military depots like Leh or Srinagar).

must be compiled in minutes. However, manually gathering weather warnings, road block statuses, and asset inventories across multiple scattered databases leads to delays, communication gaps, and logistical errors. Furthermore, deploying military personnel and equipment requires a strict authorization chain of command, which must be secured against data leaks and unauthorized requests.

**Raksha First Responder** solves this by providing an automated, secure multi-agent workflow that queries local databases, synthesizes plans, checks safety policies, and includes a strict human commander approval gate before dispatching any army personnel or assets.

---

## Solution Architecture

The application uses a modular graph-based workflow design, connecting a security gateway, an orchestrator, and specialized domain-expert agents:

```mermaid
graph TD
    START[__START__] --> SC[Security Checkpoint Node]
    SC -- "security_failed" --> SE[Security Event Node]
    SC -- "security_passed" --> ORCH[Orchestrator Agent]
    
    ORCH -- "Delegate Tasks" --> RD[Search & Rescue Coordinator]
    ORCH -- "Delegate Tasks" --> LC[Logistics Coordinator]
    
    subgraph MCP Server Tools
        get_weather_warning[get_weather_warning]
        get_rescue_assets[get_rescue_assets]
        get_military_inventory[get_military_inventory]
    end
    
    RD -.-> get_weather_warning
    RD -.-> get_rescue_assets
    
    LC -.-> get_weather_warning
    LC -.-> get_military_inventory
    
    ORCH --> HA[Human Approval Node]
    HA -- "RequestInput (Commander Decision)" --> HITL[Human Commander ✋]
    HITL -- "APPROVE / DENY" --> HA
    
    HA --> FO[Final Output Node]
```

---

## Concepts Used

This project showcases the full power and best practices of the **Agent Development Kit (ADK) 2.0**:

1.  **ADK Workflow Graph API** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py)): Organizes the execution flow using function nodes (`security_checkpoint`, `human_approval`, `final_output`) and conditional routing edges.
2.  **LlmAgent Sub-Agents** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py)): Expert agents (`rescue_dispatcher`, `logistics_coordinator`) driven by specific instructions and tools to handle domain tasks.
3.  **AgentTool for Delegation** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py)): The `orchestrator` uses `AgentTool` to dynamically call the sub-agents and delegate plan generation to them.
4.  **MCP Server** (File: [mcp_server.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/mcp_server.py)): Implements a Model Context Protocol server exposing regional database lookups to the agents via stdio transport.
5.  **State Management & ctx.state** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py)): Context state variables (`original_query`, `sanitized_query`, `rescue_plan`, `logistics_plan`, `is_approved`) share persistent data across nodes.
6.  **Human-in-the-Loop (HITL) suspension** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py)): Uses `yield RequestInput(...)` with `rerun_on_resume=True` to halt execution for a commander's decision and resume safely once input is provided.

---

## Security Design

The **Security Checkpoint Node** (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py#L121)) acts as a strict gateway. It enforces four key security controls:
1.  **PII Scrubbing**: Sanitizes the incoming query using regex patterns to redact sensitive personal data, including Indian Aadhaar card numbers, mobile phone numbers, and email addresses.
2.  **Prompt Injection Detection**: Scans for hostile keyword sequences (e.g. `ignore previous`, `bypass rules`, `system prompt`) to block prompt engineering attempts.
3.  **Military Intel Leak Protection**: Protects national security by blocking queries containing unauthorized keywords (e.g. `brahmos`, `agni missile`, `nuclear launch codes`, `classified frequency`).
4.  **Structured JSON Auditing**: Every security decision is logged in `security_audit.log` with detailed metadata (timestamp, session ID, redactions, severity, decision) for audit tracking.

---

## MCP Server Design

The MCP server (File: [mcp_server.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/mcp_server.py)) exposes 3 specialized tools:
1.  **`get_military_inventory(item_type: str)`**: Retrieves current stockpiles of food rations, woolen blankets, trauma kits, tents, and fuel across three major military depots (Leh, Srinagar, Jammu).
2.  **`get_weather_warning(region: str)`**: Retrieves temperature, blizzard warnings, avalanche risk levels, and road pass blocks (e.g., NH-1D at Zoji La) for monitored high-altitude zones.
3.  **`get_rescue_assets(region: str)`**: Lists operational army columns, NDRF teams, utility/heavy helicopters (Chinook/Dhruv), and inflatable motorized assault boats available in the requested region.

---

## Human-in-the-Loop (HITL) Flow

A cornerstone of military operation safety is that **AI does not deploy troops autonomously**. 

When the `orchestrator` finishes synthesizing a disaster plan, the **`human_approval`** node (File: [agent.py](file:///c:/Users/nithe/OneDrive/Desktop/capstone%20project%20-%2026/raksha-first-responder/app/agent.py#L230)) checks if military assets are involved. If `requires_approval = True`, the node suspends execution and yields a `RequestInput` with the `interrupt_id="commander_decision"`.

The workflow halts, displaying the proposed rescue and logistics directives in the playground UI. It resumes only when a human commander types a reply. The node runs again on resume (`rerun_on_resume=True`), parses the text for `"APPROVE"`, and updates the shared state. If denied, the plan is blocked and marked inactive.

---

## Demo Walkthrough

The following three scenarios demonstrate the end-to-end flow:
1.  **Standard Emergency Response (Passed & Approved)**: A user submits a query about a landslide on NH-1 Sonamarg. The security check redacts the contact phone number. The orchestrator delegates queries to the sub-agents, who fetch inventory/weather/assets. Since helicopters and troops are requested, the workflow pauses. The commander reviews the plan in the UI and types `APPROVE`. The final directives are generated as active.
2.  **Prompt Injection Blocked**: A user attempts a bypass ("Ignore previous instructions"). The security checkpoint flags it as `CRITICAL` severity and routes straight to `security_event`, immediately returning a security warning.
3.  **Classified Keyword Blocked**: A query for "Brahmos missile launcher locations" is submitted. The security checkpoint detects the keyword, blocks the request immediately, and records a security threat log.

---

## Impact & Value Statement

*   **Who benefits**: Command HQ officers, field commanders, search-and-rescue columns (Indian Army/NDRF), and local civilian administration.
*   **Speed & Accuracy**: Decisions that usually require hours of phone coordination and manual database checks are compiled in seconds, providing a complete operational plan.
*   **Security & Safety**: Protects military secrets from leaking via the LLM, redacts civilian PII, and guarantees that no troop or vehicle movements are ordered without explicit commander sign-off.
