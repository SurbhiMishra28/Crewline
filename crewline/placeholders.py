"""Clearly labeled stand-in output used when LLM_API_KEY is not set. No model is called."""
import json
import re

BANNER = "PLACEHOLDER OUTPUT: no LLM_API_KEY is set, so no model was called. Add a key in .env for real work."


def _doc(title, client, lines):
    body = "\n".join(f"- {x}" for x in lines)
    pad = ("This is stand-in text so you can test the approval flow, the automated checks and the file saving. "
           "Replace it by setting LLM_API_KEY in .env and rejecting this task so the agent redoes it for real.")
    return f"> {BANNER}\n\n# {title} for {client}\n\n{body}\n\n{pad}\n"


def make(agent, kind, user, ctx):
    client = ctx.get("client", "the client")
    if kind == "plan":
        return json.dumps({
            "plan": f"> {BANNER}\n\n## Plan for {client}\n1. Marketing writes copy, SEO audit, keyword research, on-page SEO, off-page SEO, technical SEO, social posts, video scripts, carousels, GMB and DP kit.\n"
                    "2. Engineering builds the website or web app frontend and backend.\n"
                    "3. AI adds an FAQ assistant.\n4. QA reports.\n5. Sales drafts outreach from real public listings.\n6. Orchestrator delivers.",
            "briefs": {k: f"[placeholder] {k} brief for {client}." for k in
                       ("sales_manager", "marketing_manager", "engineering_manager", "ai_lead")}})
    if kind == "review":
        return json.dumps({"verdict": "approve", "strengths": ["(placeholder review) No model was consulted."],
                           "problems": [BANNER], "fix": "Set LLM_API_KEY for a real review."})
    if agent == "frontend_dev":
        return (f"FILE: index.html\n```html\n<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
                f"<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n<title>{client}</title>\n"
                "<link rel=\"stylesheet\" href=\"style.css\"></head>\n<body>\n<!-- " + BANNER + " -->\n"
                f"<main><h1>{client}</h1><p>Placeholder page.</p>\n<form id=\"book\"><input name=\"name\" required>"
                "<button>Book</button></form></main>\n<script src=\"script.js\"></script>\n</body></html>\n```\n\n"
                "FILE: style.css\n```css\n/* " + BANNER + " */\nbody{font-family:system-ui;margin:2rem}\n```\n\n"
                "FILE: script.js\n```js\n// " + BANNER + "\ndocument.getElementById('book').addEventListener('submit',e=>{e.preventDefault();});\n```\n\nNOTES:\n- Placeholder.\n")
    if agent == "backend_dev":
        return ("FILE: api.py\n```python\n# " + BANNER + "\nfrom fastapi import FastAPI\n\napp = FastAPI()\n\n\n"
                "@app.post('/api/bookings')\ndef create_booking(b: dict):\n    return {'ok': True}\n```\n\n"
                "FILE: requirements.txt\n```text\nfastapi\nuvicorn\n```\n\nNOTES:\n- Placeholder.\n")
    if agent == "ai_engineer":
        return ("FILE: assistant.js\n```js\n// " + BANNER + "\n(function(){var b=document.createElement('button');"
                "b.textContent='Ask';document.body.appendChild(b);})();\n```\n\n"
                "FILE: faq.json\n```json\n[{\"q\":\"placeholder?\",\"a\":\"placeholder\"}]\n```\n\nNOTES:\n- Placeholder.\n")
    if agent == "sales_exec":
        leads = ctx.get("leads") or []
        drafts = [{"lead": l["name"], "subject": f"A website for {l['name']}",
                   "body": f"[placeholder draft] Hello {l['name']}, Crewline builds websites. Reply STOP to opt out."} for l in leads]
        note = (f"{len(leads)} public listing(s) found" if leads else
                "NO PUBLIC LISTINGS FOUND. No drafts were created; set a business type and area and run again.")
        return (_doc("Leads and outreach drafts", client, [note]) +
                "\nDRAFTS_JSON:\n```json\n" + json.dumps(drafts, indent=2) + "\n```\n\nCALL_SCRIPT:\n[placeholder] Hi, this is ... from Crewline.\n")
    titles = {"content_writer": "Website copy", "seo_specialist": "Google Business Profile and DP kit",
              "seo_analyst": "SEO audit and strategy", "keyword_researcher": "Keyword research",
              "onpage_seo": "On-page SEO", "offpage_seo": "Off-page SEO", "technical_seo": "Technical SEO",
              "qa_engineer": "QA report",
              "social_manager": "Launch social posts", "orchestrator": "Final delivery report"}
    m = re.search(r"YOUR TASK: ([^\n]+)", user or "")
    title = m.group(1).strip() if m else titles.get(agent, "Report")
    approved = ctx.get("approved") or []
    lines = ["Item one (placeholder)", "Item two (placeholder)"] + [f"Approved earlier: {a}" for a in approved]
    return _doc(title, client, lines)
