"""공통 설정. .env 파일의 값을 읽어 옵니다. (담당: 백엔드 / 직접 작성)"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    # override=True: PC 환경변수(예: 개인 OPENAI_API_KEY)보다 프로젝트 .env 값을 우선
    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)
except ImportError:  # python-dotenv 가 없어도 환경변수로 동작
    pass

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "app.db"

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "demo")       # demo | openai | local
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "") or None

PRICE_INPUT_PER_1K_WON = float(os.getenv("PRICE_INPUT_PER_1K_WON", "0") or 0)
PRICE_OUTPUT_PER_1K_WON = float(os.getenv("PRICE_OUTPUT_PER_1K_WON", "0") or 0)
