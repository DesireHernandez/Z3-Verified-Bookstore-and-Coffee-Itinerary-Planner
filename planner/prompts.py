from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

PARSE_SYSTEM_PROMPT = (PROMPTS_DIR / "parser.txt").read_text(encoding="utf-8")
PROPOSE_SYSTEM_PROMPT = (PROMPTS_DIR / "proposer.txt").read_text(encoding="utf-8")
