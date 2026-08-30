"""Task definitions for ActorAgents.

Each task is a dict with:
  - name: identifier for the task
  - agent_name: name of the ActorAgent that will handle it
  - role: the agent's role description
  - prompt: the task prompt sent to the agent

Add your own tasks below or modify the existing ones.
"""

TASKS: list[dict] = [
    {
        "name": "billing_summary",
        "agent_name": "BillingAnalyst",
        "role": "Billing and payment analysis specialist",
        "max_steps": 30,
        "prompt": (
            "Analyze the billing history for account MERID-001 (Meridian Health).\n"
            "\n"
            "billing is an event log (event_type: invoice_issued, payment_received, "
            "credit_note_issued, refund_completed, adjustment, reconciled, etc.) — there is "
            "not one row per invoice, so never sum the amount column blindly. Use "
            "query_context (SQL) grouped by event_type for every total; do not sum numbers "
            "parsed from read_context's text output.\n"
            "\n"
            "1. Compute total invoiced vs total paid via query_context.\n"
            "2. Identify any late payments or outstanding invoices. Before reporting an "
            "invoice as outstanding, use query_context to check for billing rows sharing "
            "that invoice_id regardless of account_id — some legitimate payment rows have "
            "a blank account_id and would otherwise look like a missing payment.\n"
            "3. Create a PDF report called 'billing_summary_merid001.pdf' with:\n"
            "   - A summary paragraph of the billing relationship\n"
            "   - A table of all invoices with their status and amounts\n"
            "   - Notable findings (disputes, credits, late payments) as a 'list' section "
            "with a bold lead-in per item, not one paragraph with inline numbering"
        ),
    },
    {
        "name": "usage_trends",
        "agent_name": "UsageAnalyst",
        "role": "Product usage and adoption analyst",
        "prompt": (
            "Analyze product usage trends for account MERID-001 (Meridian Health).\n"
            "1. Read the product_usage data.\n"
            "2. Identify trends: is usage growing, flat, or declining?\n"
            "3. Break down usage by department if possible.\n"
            "4. Create a PDF report called 'usage_trends_merid001.pdf' with:\n"
            "   - A summary of overall usage trends\n"
            "   - A table showing usage over time\n"
            "   - A chart visualizing the trend"
        ),
    },
    {
        "name": "support_health",
        "agent_name": "SupportAnalyst",
        "role": "Customer support and satisfaction analyst",
        "prompt": (
            "Analyze support ticket history for account MERID-001 (Meridian Health).\n"
            "1. Read the support_tickets data.\n"
            "2. Categorize tickets by type/severity.\n"
            "3. Assess resolution times and identify recurring issues.\n"
            "4. Create a PDF report called 'support_health_merid001.pdf' with:\n"
            "   - A summary of support health\n"
            "   - A table of tickets with status and resolution\n"
            "   - Recommendations for improvement"
        ),
    },
    # -----------------------------------------------------------------------
    # TODO: Add your own tasks here during the live coding session.
    # Example:
    # {
    #     "name": "account_risk_assessment",
    #     "agent_name": "RiskAnalyst",
    #     "role": "Account risk and churn prediction analyst",
    #     "prompt": "...",
    # },
    # -----------------------------------------------------------------------
]
