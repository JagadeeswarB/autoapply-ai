"""MCP server that gives Hermes the resume tools. Files stay inside the project's own folders."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer

from orchestration.resume_workflow import tailor_resume
from services import paths
from services.resume_parser import load_master, read_lines, resume_text

mcp = MCPServer("autoapply-resume")


@mcp.tool()
def get_master_resume_status() -> str:
    """Check whether a master resume is available."""
    path = paths.get_master_file()
    return f"Master resume available: {path.name}" if path else "No master resume uploaded."


@mcp.tool()
def read_master_resume() -> str:
    """Read the text of the master resume. It is the only source of facts about the candidate."""
    path = paths.get_master_file()
    if not path:
        return "ERROR: Master resume not found."
    return resume_text(read_lines(load_master(path)))[:30000] or "ERROR: No text could be read."


@mcp.tool()
def tailor_resume_for_job(job_id: str) -> str:
    """Create a tailored, fact-checked DOCX resume for a saved job. Takes several minutes."""
    try:
        report = tailor_resume(job_id.strip())
    except Exception as error:
        return f"ERROR: {error}"
    rejected = sum(not change["accepted"] for change in report["changes"])
    return (f"SUCCESS: {report['file']}\nSkill match: {report['match']['score']}%\n"
            f"Rewrites rejected by the fact check: {rejected}\nProblems: {len(report['problems'])}")


if __name__ == "__main__":
    mcp.run(transport="stdio")
