import asyncio
import sys

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.exceptions import GrowthDeskError
from app.services.auth_service import reset_demo_passwords


async def _main() -> int:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        try:
            summary = await reset_demo_passwords(db, settings)
        except GrowthDeskError as exc:
            print(f"Refused: {exc.message}", file=sys.stderr)
            return 1

    print(
        f"Demo passwords synchronized to configured .env values for "
        f"{summary['admin_email']} and {summary['marketer_email']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
