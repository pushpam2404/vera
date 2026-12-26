"""16 MiB FAT16 image with made-up personal data (one kept, one deleted file), scanned once by bulk_extractor."""
import json, subprocess
from pathlib import Path
from tests.fixtures.fat_image import make_fat16_image_with_deleted_file

out = Path(__file__).parent
img = out / "pii_16M.img"
kept = b"Contact: Alex Example <alex.example@example.com>\r\nPhone: (202) 555-0147\r\nSite: http://www.example.com/team\r\n"
deleted = b"Owner: Sam Sample <sam.sample@example.org>\r\nPhone: (202) 555-0188\r\nPortal: https://portal.example.org/login\r\n"
make_fat16_image_with_deleted_file(str(img), size_bytes=16 << 20, deleted_content=deleted, kept_content=kept)
cmd = ["bulk_extractor", "-o", str(out / "out"), str(img)]
subprocess.run(cmd, check=True, capture_output=True)
files = sorted(p.name for p in (out / "out").glob("*.txt") if p.stat().st_size)
(out / "results.json").write_text(json.dumps({"command": " ".join(cmd), "non_empty_files": files}, indent=1))
print(len(files), files)
