import asyncio

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.services.auth_service import bootstrap_demo_auth


async def main() -> None:
    settings = get_settings()
    async with AsyncSessionLocal() as db:
        result = await bootstrap_demo_auth(db, settings)
        print("Bootstrapped demo auth & workspaces:", result)


if __name__ == "__main__":
    asyncio.run(main())
