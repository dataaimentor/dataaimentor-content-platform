# Department rule books and playbooks

Instead of adding more agents, each department shares two books:

- `RULEBOOK.md`: hard rules. Every agent in the department follows them; a rule changes only when the owner says so.
- `PLAYBOOK.md`: how the department does its work, what worked and what did not, with numbers. Its "Latest numbers" block is rewritten by the workflow after each analytics run (`scripts/update_playbooks.py`).

Departments and members are in `config/departments.json`. Each department's manager, and the orchestrator, read every book. Agents get their department's rules and latest numbers at the top of their model prompt (`content_platform.playbooks.prompt_preamble`).

| Department | Manager | Members |
|---|---|---|
| research | topic_scout | opportunity_scout, research_agent, research_scout, competitor_intel |
| content | hook_agent | scriptwriter, content_strategy_agent, fact_check |
| production | visual_director | storyboard, uniqueness, typography, palette, motion, voice |
| qa | frame_qa_critic | qa_critic, technical_qa_agent, reliability_agent |
| distribution | publisher_agent | caption_cta, pdf_agent, community_agent, archivist_agent |
| analytics | analytics_feedback | (alone) |

To change a rule, edit the RULEBOOK in a PR, so every change can be reverted.
