"""
Modul Otomatisasi Pembuatan Kuis Wordwall (Gameshow Quiz AI - 25 Soal Mudah, 4 Pilihan Jawaban)
& Penempatan Otomatis ke Subfolder Mata Pelajaran/Kelas (`https://wordwall.net/teacher/35799213`).

Alur Otomatis (100% Gratis / Rp 0):
1. Mengecek apakah topik/video sudah memiliki link kuis spesifik di `wordwall_links_map.json`.
2. Menentukan ID Subfolder Kelas yang tepat dari 61 subfolder bertingkat yang sudah dibuat:
   - `Fikih MI, MTs, MA` -> `Fikih Kelas 1 MI` .. `Fikih Kelas 12 MA`
   - `Akidah Akhlak MI, MTs, MA` -> `Akidah Akhlak Kelas 1 MI` .. `Akidah Akhlak Kelas 12 MA`
   - `Al-Qur'an Hadis MI, MTs, MA` -> `Al-Qur'an Hadis Kelas 1 MI` .. `Al-Qur'an Hadis Kelas 12 MA`
   - `SKI MI, MTs, MA` -> `SKI Kelas 3 MI` .. `SKI Kelas 12 MA`
   - `PAI K13` -> `PAI K13 Kelas 1` .. `PAI K13 Kelas 12`
   - `PAI Merdeka` -> `Kelas 1 SD` .. `Kelas 12 SMA`
3. Jika sesi Headless Playwright (`WORDWALL_STORAGE_STATE_JSON` / profil browser) tersedia di Cloud / Runner:
   - Membuka `https://wordwall.net/create/entercontent?templateId=69&folderId=<target_folder_id>`
   - Mengklik tombol `AI`, mengisi instruksi:
     `25 soal mudah dengan 4 pilihan jawaban sesuai topik <Topik>`
   - Mengklik `Generate` -> `Done` -> `Share` -> `Publish` (Public)
   - Menyimpan link `https://wordwall.net/resource/<id>` ke `wordwall_links_map.json` untuk dipasang otomatis di Deskripsi & Komentar YouTube.
"""

import os
import re
import json
from typing import Optional, Dict, Any, Tuple
from book_cover_helper import parse_textbook_metadata, parse_kitab_metadata

WORDWALL_TEACHER_URL = "https://wordwall.net/teacher/35799213"
WORDWALL_MAP_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wordwall_links_map.json")


def determine_wordwall_target_folder_id(filename_or_title: str, wmap: Dict[str, Any]) -> Tuple[Optional[str], str]:
    """
    Menentukan `(folder_id, clean_quiz_title)` di Wordwall berdasarkan nama file / judul video
    tanpa mengubah struktur folder yang sudah ada.
    """
    folder_ids = wmap.get("folder_ids", {})
    meta = parse_textbook_metadata(filename_or_title)
    subj = meta.get("subject_code") or ""
    kls = meta.get("kelas")
    bab = meta.get("bab")
    topic = meta.get("clean_topic") or os.path.splitext(filename_or_title)[0]

    subj_key = subj
    if subj in ("PAIBP", "PAI"):
        subj_key = "PAI Merdeka"
    elif "qur" in subj.lower():
        subj_key = "Al-Quran Hadis"

    target_fid = None
    if subj_key in folder_ids:
        s_map = folder_ids[subj_key]
        if kls and str(kls) in s_map:
            target_fid = s_map[str(kls)]
        else:
            target_fid = s_map.get("parent")

    jenjang = meta.get("jenjang_full") or ""
    if subj and kls and bab:
        j_str = f" {jenjang}" if jenjang else f" Kelas {kls}"
        quiz_title = f"{subj}{j_str} Bab {bab} - {topic}"[:90]
    else:
        quiz_title = os.path.splitext(filename_or_title)[0].replace("_", " ").strip()[:90]

    return target_fid, quiz_title


def create_wordwall_gameshow_quiz_headless(
    topic_or_filename: str,
    storage_state_path: Optional[str] = None,
) -> Optional[str]:
    """
    Membuat Gameshow Quiz AI (25 soal mudah dengan 4 pilihan jawaban sesuai topik) secara otomatis
    menggunakan Playwright Headless jika sesi login Wordwall tersedia.
    """
    state_file = storage_state_path or os.environ.get("WORDWALL_STORAGE_STATE_PATH", "")
    state_json_env = os.environ.get("WORDWALL_STORAGE_STATE_JSON", "")

    if not state_file and not state_json_env:
        return None

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None

    wmap: Dict[str, Any] = {}
    if os.path.exists(WORDWALL_MAP_PATH):
        try:
            with open(WORDWALL_MAP_PATH, "r", encoding="utf-8") as f:
                wmap = json.load(f)
        except Exception:
            wmap = {}

    folder_id, quiz_title = determine_wordwall_target_folder_id(topic_or_filename, wmap)
    folder_param = f"&folderId={folder_id}" if folder_id else ""
    enter_url = f"https://wordwall.net/create/entercontent?templateId=69{folder_param}&fromBanner=False"
    ai_prompt = f"25 soal mudah dengan 4 pilihan jawaban sesuai topik {quiz_title}"

    tmp_state_path = ""
    if state_json_env and not (state_file and os.path.exists(state_file)):
        import tempfile
        tmp_state_path = tempfile.mktemp(suffix=".json")
        with open(tmp_state_path, "w", encoding="utf-8") as sf:
            sf.write(state_json_env)
        state_file = tmp_state_path

    created_url = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(storage_state=state_file if os.path.exists(state_file) else None)
            page = context.new_page()
            page.goto(enter_url, wait_until="networkidle", timeout=45000)

            # 1. Klik tombol AI di editor Wordwall
            ai_btn = page.locator("text=AI").first
            ai_btn.click(timeout=15000)

            # 2. Isi instruksi: "25 soal mudah dengan 4 pilihan jawaban sesuai topik ..."
            ta = page.locator("textarea").first
            ta.fill(ai_prompt)

            # 3. Klik Generate dan tunggu 25 soal selesai dibuat
            gen_btn = page.locator("button:has-text('Generate'), .js-generate-button").first
            gen_btn.click(timeout=15000)
            page.wait_for_timeout(14000)

            # 4. Pastikan judul sesuai topik dan klik Done
            title_input = page.locator("input.js-activity-title, input[placeholder*='Title'], input[type='text']").first
            if title_input.is_visible():
                title_input.fill(quiz_title)
            done_btn = page.locator("button:has-text('Done'), a:has-text('Done'), .js-done-button").first
            done_btn.click(timeout=20000)
            page.wait_for_url(re.compile(r"/resource/\d+"), timeout=30000)

            m_id = re.search(r"/resource/(\d+)", page.url)
            if m_id:
                act_id = m_id.group(1)
                # 5. Publikasikan (Share -> Publish) agar viewer YouTube bisa langsung memainkannya
                try:
                    page.goto(
                        f"https://wordwall.net/resourceajax/publish?activityId={act_id}&subjects=&agebands=&topics=&title={quiz_title}&pageId=1",
                        timeout=15000,
                    )
                except Exception:
                    pass
                created_url = f"https://wordwall.net/resource/{act_id}"

                # Simpan ke wordwall_links_map.json
                norm_k = re.sub(r"[^a-z0-9]+", "", quiz_title.lower())
                wmap.setdefault("by_norm_key", {})[norm_k] = created_url
                wmap.setdefault("items", []).append(
                    {"id": act_id, "folder": str(folder_id or "Root"), "title": quiz_title, "url": created_url}
                )
                with open(WORDWALL_MAP_PATH, "w", encoding="utf-8") as wf:
                    json.dump(wmap, wf, ensure_ascii=False, indent=2)
            browser.close()
    except Exception as e:
        print(f"[INFO WORDWALL HEADLESS] {e}")
    finally:
        if tmp_state_path and os.path.exists(tmp_state_path):
            try:
                os.remove(tmp_state_path)
            except OSError:
                pass

    return created_url
