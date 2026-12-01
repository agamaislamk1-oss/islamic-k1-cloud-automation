"""
Worker 24/7 Cloud (0 Kredit Antigravity, Rp 0) untuk Membuat Batch Kuis AI Wordwall
(Gameshow Quiz - 25 Soal Mudah, 4 Pilihan Jawaban, Public) dari `wordwall_quiz_queue.json`.

Dijalankan otomatis oleh GitHub Actions (`.github/workflows/wordwall_auto_quiz_24x7.yml`)
atau secara lokal tanpa perlu membuka browser/Antigravity.
"""

import os
import sys
import json
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent
QUEUE_PATH = BASE_DIR / "wordwall_quiz_queue.json"
MAP_PATH = BASE_DIR / "wordwall_links_map.json"

from wordwall_auto_creator import (
    resolve_storage_state_file,
    create_one_quiz_on_page,
    record_quiz_in_map,
)


def main() -> int:
    max_per_run = int(os.environ.get("WORDWALL_MAX_QUIZZES_PER_RUN", "12"))
    delay_sec = int(os.environ.get("WORDWALL_DELAY_SECONDS", "6"))
    headless = os.environ.get("WORDWALL_HEADLESS", "true").lower() != "false"

    if not QUEUE_PATH.exists():
        print(f"[ERROR] File antrian tidak ditemukan: {QUEUE_PATH}")
        return 1

    wmap = json.loads(MAP_PATH.read_text(encoding="utf-8")) if MAP_PATH.exists() else {}
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))

    # Filter hanya item yang belum ada link spesifiknya di wordwall_links_map.json
    pending = []
    for item in queue:
        mk = item.get("map_key")
        kb = item.get("kb_key")
        if mk and kb and kb in wmap.get(mk, {}):
            continue
        pending.append(item)

    print(f"=== WORDWALL 24/7 BATCH WORKER ===")
    print(f"Total antrian tersisa : {len(pending)} / {len(queue)} kuis")
    print(f"Target batch kali ini : maks {max_per_run} kuis (headless={headless})")

    if not pending:
        print("[SELESAI] Semua kuis dalam antrian sudah 100% terbuat dan dipetakan!")
        return 0

    state_file, is_temp = resolve_storage_state_file()
    if not state_file:
        print("[ERROR] Sesi login Wordwall tidak ditemukan (WORDWALL_STORAGE_STATE_JSON / wordwall_storage_state.json).")
        return 2

    from playwright.sync_api import sync_playwright

    created_count = 0
    failed_count = 0
    stop_reason = None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=headless)
            context = browser.new_context(
                storage_state=state_file,
                viewport={"width": 1366, "height": 900},
            )
            page = context.new_page()

            # Cek cepat sesi login di /myactivities
            page.goto("https://wordwall.net/myactivities", wait_until="domcontentloaded", timeout=45000)
            if "/account/login" in page.url.lower() or "/login" in page.url.lower():
                print("[ERROR] Sesi login Wordwall sudah kadaluarsa! Perlu jalankan login_wordwall_once.py lagi.")
                browser.close()
                return 3

            print("[OK] Sesi login Wordwall aktif & terverifikasi!")

            for idx, item in enumerate(pending[:max_per_run], 1):
                q_title = item["quiz_title"]
                fid = item["folder_id"]
                fname = item["folder_name"]
                ai_prompt = item["ai_prompt"]
                mk = item["map_key"]
                kb = item["kb_key"]

                print(f"\n[{idx}/{min(len(pending), max_per_run)}] Membuat: {q_title} (folderId={fid} / {fname})")
                try:
                    act_id, res_or_err = create_one_quiz_on_page(page, fid, q_title, ai_prompt)
                    if act_id and res_or_err and res_or_err.startswith("https://"):
                        record_quiz_in_map(
                            wmap=wmap,
                            act_id=act_id,
                            resource_url=res_or_err,
                            quiz_title=q_title,
                            folder_id=fid,
                            folder_name=fname,
                            map_key=mk,
                            kb_key=kb,
                        )
                        created_count += 1
                        print(f"  [BERHASIL] {res_or_err} -> tersimpan di wordwall_links_map.json ({mk}[{kb}])")
                    else:
                        failed_count += 1
                        print(f"  [GAGAL] {res_or_err}")
                        if res_or_err in ("SESSION_EXPIRED", "AI_RATE_LIMITED"):
                            stop_reason = res_or_err
                            break
                except Exception as exc:
                    failed_count += 1
                    print(f"  [ERROR] {type(exc).__name__}: {exc}")

                if idx < min(len(pending), max_per_run):
                    time.sleep(delay_sec)

            browser.close()
    finally:
        if is_temp and state_file and os.path.exists(state_file):
            try:
                os.remove(state_file)
            except OSError:
                pass

    remaining_after = len(pending) - created_count
    print("\n=== RINGKASAN BATCH ===")
    print(f"Berhasil dibuat : {created_count}")
    print(f"Gagal / Skip    : {failed_count}")
    print(f"Sisa antrian    : {remaining_after}")
    if stop_reason:
        print(f"Berhenti awal   : {stop_reason}")
        if stop_reason == "SESSION_EXPIRED":
            return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
