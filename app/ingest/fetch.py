import math
import re
import time
from pathlib import Path

import httpx

from app.config import RAW_DIR, SEBI_AJAX_URL, SEBI_INTM_IDS, SOURCES

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
PAGE_SIZE = 25


def _client(transport=None) -> httpx.Client:
    return httpx.Client(timeout=30, headers={"User-Agent": USER_AGENT},
                        follow_redirects=True, transport=transport)


def _save(raw_dir: Path, key: str, number: int, html: str) -> None:
    folder = raw_dir / key
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{number}.html").write_text(html, encoding="utf-8")


def fetch_rbi(transport=None, raw_dir: Path = RAW_DIR) -> str:
    with _client(transport) as client:
        response = client.get(SOURCES["rbi_alert"].url)
        response.raise_for_status()
    _save(raw_dir, "rbi_alert", 1, response.text)
    return response.text


def fetch_sebi(intm_id: int, transport=None, pause: float = 1.0,
               raw_dir: Path = RAW_DIR) -> list[str]:
    key = next(k for k, v in SEBI_INTM_IDS.items() if v == intm_id)
    with _client(transport) as client:
        response = client.get(SOURCES[key].url)
        response.raise_for_status()
        pages = [response.text]
        _save(raw_dir, key, 1, response.text)
        total = re.search(r"of\s+(\d+)\s+records", response.text)
        if not total:
            raise ValueError(f"{key}: record count not found on first page")
        for index in range(1, math.ceil(int(total[1]) / PAGE_SIZE)):
            time.sleep(pause)
            response = client.post(SEBI_AJAX_URL, headers={
                "Referer": SOURCES[key].url, "X-Requested-With": "XMLHttpRequest",
            }, data={
                "nextValue": str(index), "next": "n", "intmId": str(intm_id),
                "contPer": "", "name": "", "regNo": "", "email": "", "location": "",
                "exchange": "", "affiliate": "", "alp": "", "doDirect": str(index),
                "intmIds": "",
            })
            response.raise_for_status()
            pages.append(response.text)
            _save(raw_dir, key, index + 1, response.text)
    return pages
