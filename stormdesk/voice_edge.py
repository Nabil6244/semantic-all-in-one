"""Edge neural voice, one file per line, all lines at once (runs under a Python that has edge_tts, e.g. /opt/miniconda3).

usage: python voice_edge.py lines.json out_dir voice rate      -> out_dir/l000.mp3 ... ; prints 'ok N'
Each line is fetched on its own so its length is exact (the video's timeline is built from these lengths).
"""
import asyncio
import json
import sys
from pathlib import Path

import edge_tts


async def one(sem, text, path, voice, rate):
    async with sem:
        for attempt in range(4):
            try:
                await asyncio.wait_for(edge_tts.Communicate(text, voice, rate=rate).save(str(path)), timeout=60)
                if path.stat().st_size > 1000:
                    return True
            except Exception:
                await asyncio.sleep(2 + 3 * attempt)
        return False


async def main(lines, out, voice, rate):
    sem = asyncio.Semaphore(10)
    out.mkdir(parents=True, exist_ok=True)
    res = await asyncio.gather(*[one(sem, t, out / f"l{i:03d}.mp3", voice, rate) for i, t in enumerate(lines)])
    print("ok", sum(res), "of", len(res))
    return all(res)


if __name__ == "__main__":
    lines = json.loads(Path(sys.argv[1]).read_text())
    ok = asyncio.run(main(lines, Path(sys.argv[2]), sys.argv[3], sys.argv[4]))
    sys.exit(0 if ok else 1)
