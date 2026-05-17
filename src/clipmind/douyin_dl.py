import asyncio
import sys
from pathlib import Path

# Important path fix for importing src
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DOUK_DOWNLOADER_DIR = PROJECT_ROOT / "vendor" / "douk-downloader"
sys.path.append(str(DOUK_DOWNLOADER_DIR))

from src.application import TikTokDownloader
from src.application.main_terminal import TikTok

async def _dl():
    if len(sys.argv) < 2:
        return
    url = sys.argv[1]
    async with TikTokDownloader() as core:
        core.check_config()
        await core.check_settings(False)
        t = TikTok(core.parameter, core.database)
        
        ids = await t.links.run(url) # detail is the default? Actually earlier grep showed: `await link_obj.run(url)`
        if any(ids):
            root, params, logger = t.record.run(t.parameter)
            async with logger(root, console=t.console, **params) as record:
                await t._handle_detail(ids, False, record)

if __name__ == "__main__":
    asyncio.run(_dl())
