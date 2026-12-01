"""
Modul Otomatisasi Pembuatan Kuis Wordwall (Gameshow Quiz AI - 25 Soal Mudah, 4 Pilihan Jawaban)
& Penempatan Otomatis ke Subfolder Mata Pelajaran/Kelas (`https://wordwall.net/teacher/35799213`).

100% Gratis (Rp 0) & 0 Kredit Antigravity — berjalan menggunakan Playwright Headless
dengan sesi login Wordwall Pro yang tersimpan di GitHub Actions Secret (`WORDWALL_STORAGE_STATE_JSON`)
atau file lokal `wordwall_storage_state.json`.
"""

import os
import re
import json
import tempfile
from typing import Optional, Dict, Any, Tuple

WORDWALL_TEACHER_URL = "https://wordwall.net/teacher/35799213"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORDWALL_MAP_PATH = os.path.join(BASE_DIR, "wordwall_links_map.json")
DEFAULT_STORAGE_STATE_PATH = os.path.join(BASE_DIR, "wordwall_storage_state.json")


def resolve_storage_state_file(storage_state_path: Optional[str] = None) -> Tuple[Optional[str], bool]:
    """
    Mengembalikan `(path_file_json, is_temp_file)` untuk Playwright `storage_state`.
    Prioritas:
    1. Argumen eksplisit `storage_state_path`
    2. Environment `WORDWALL_STORAGE_STATE_PATH`
    3. Environment `WORDWALL_STORAGE_STATE_JSON` (GitHub Actions Secret)
    4. File lokal `wordwall_storage_state.json`
    """
    cand = storage_state_path or os.environ.get("WORDWALL_STORAGE_STATE_PATH", "")
    if cand and os.path.exists(cand):
        return cand, False

    state_json_env = os.environ.get("WORDWALL_STORAGE_STATE_JSON", "").strip()
    if state_json_env:
        tmp_path = tempfile.mktemp(suffix="_ww_state.json")
        with open(tmp_path, "w", encoding="utf-8") as sf:
            sf.write(state_json_env)
        return tmp_path, True

    if os.path.exists(DEFAULT_STORAGE_STATE_PATH):
        return DEFAULT_STORAGE_STATE_PATH, False

    return None, False


def determine_wordwall_target_folder_id(filename_or_title: str, wmap: Dict[str, Any]) -> Tuple[Optional[str], str, Optional[str], Optional[str]]:
    """
    Menentukan `(folder_id, clean_quiz_title, map_key, kb_key)` di Wordwall berdasarkan nama file / judul video
    tanpa mengubah struktur folder yang sudah ada.
    """
    folder_ids = wmap.get("folder_ids", {})
    try:
        from book_cover_helper import parse_textbook_metadata
        meta = parse_textbook_metadata(filename_or_title)
    except Exception:
        meta = {}
    subj = meta.get("subject_code") or ""
    kls = meta.get("kelas")
    bab = meta.get("bab")
    topic = meta.get("clean_topic") or os.path.splitext(filename_or_title)[0]

    subj_key = subj
    map_key = None
    low = (filename_or_title or "").lower()
    if "pai k13" in low or "paik13" in low:
        subj_key = "PAI K13"
        map_key = "pai_k13_kelas_bab"
    elif subj in ("PAIBP", "PAI"):
        subj_key = "PAI Merdeka"
        map_key = "pai_kelas_bab"
    elif "qur" in subj.lower() or "quran" in low or "qur'an" in low:
        subj_key = "Al-Quran Hadis"
        map_key = "quran_hadis_kelas_bab"
    elif "fikih" in subj.lower() or "fiqih" in low:
        subj_key = "Fikih"
        map_key = "fikih_kelas_bab"
    elif "akidah" in subj.lower() or "akidah" in low:
        subj_key = "Akidah Akhlak"
        map_key = "akidah_kelas_bab"
    elif "ski" in subj.lower() or "sejarah kebudayaan islam" in low:
        subj_key = "SKI"
        map_key = "ski_kelas_bab"

    target_fid = None
    if subj_key in folder_ids:
        s_map = folder_ids[subj_key]
        if kls and str(kls) in s_map:
            target_fid = s_map[str(kls)]
        else:
            target_fid = s_map.get("parent")

    jenjang = meta.get("jenjang_short") or ""
    if subj_key and kls and bab:
        j_str = f" {jenjang}" if jenjang else ""
        quiz_title = f"{subj_key}{j_str} Kelas {kls} Bab {bab} - {topic}"[:90]
    else:
        quiz_title = os.path.splitext(filename_or_title)[0].replace("_", " ").strip()[:90]

    kb_key = f"{int(kls)}_{int(bab)}" if (kls and bab) else None
    return (str(target_fid) if target_fid else None), quiz_title, map_key, kb_key


def create_one_quiz_on_page(
    page,
    folder_id: Optional[str],
    quiz_title: str,
    ai_prompt: str,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Membuat 1 Gameshow Quiz AI (25 soal mudah, 4 pilihan jawaban) di halaman Playwright yang sudah login,
    menyimpan di `folder_id`, dan mempublikasikannya sebagai Public.
    Mengembalikan `(activity_id, resource_url)` atau `(None, error_reason)`.
    """
    folder_param = f"&folderId={folder_id}" if folder_id else ""
    enter_url = f"https://wordwall.net/create/entercontent?templateId=69{folder_param}&fromBanner=False"

    page.goto(enter_url, wait_until="domcontentloaded", timeout=45000)

    # Deteksi jika sesi login habis / diarahkan ke halaman login
    if "/account/login" in page.url.lower() or "/login" in page.url.lower():
        return None, "SESSION_EXPIRED"

    # 1. Klik tombol AI di editor Wordwall
    ai_btn = page.get_by_role("button", name=re.compile(r"\bAI\b|AI", re.I)).first
    ai_btn.wait_for(state="visible", timeout=20000)
    ai_btn.click()

    # 2. Isi instruksi: "25 soal mudah dengan 4 pilihan jawaban sesuai topik ..."
    prompt_box = page.get_by_role("textbox").last
    prompt_box.wait_for(state="visible", timeout=10000)
    prompt_box.fill(ai_prompt)

    # 3. Klik Generate dan tunggu modal Generating selesai
    gen_btn = page.get_by_role("button", name=re.compile(r"^Generate$", re.I)).first
    gen_btn.click()

    gen_heading = page.get_by_role("heading", name=re.compile(r"Generating", re.I))
    try:
        gen_heading.wait_for(state="visible", timeout=8000)
    except Exception:
        pass
    gen_heading.wait_for(state="hidden", timeout=60000)

    # Cek jika terkena limit AI Wordwall
    body_low = page.locator("body").inner_text().lower()
    if "daily limit" in body_low or "too many requests" in body_low or "limit reached" in body_low:
        return None, "AI_RATE_LIMITED"

    # 4. Pastikan judul sesuai topik dan klik Done
    title_input = page.locator('.js-activity-title, input[type="text"]').first
    title_input.wait_for(state="visible", timeout=10000)
    title_input.fill(quiz_title)

    done_btn = page.get_by_role("button", name="Done").first
    done_btn.click()
    page.wait_for_url(re.compile(r"/resource/\d+"), timeout=35000)

    m_id = re.search(r"/resource/(\d+)", page.url)
    if not m_id:
        return None, f"NO_RESOURCE_ID:{page.url}"
    act_id = m_id.group(1)
    resource_url = f"https://wordwall.net/resource/{act_id}"

    # 5. Scroll ke atas dan Publikasikan (Share -> Publish -> All done)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(600)

    share_btn = page.get_by_role("link", name="Share").first
    if not share_btn.is_visible():
        share_btn = page.locator("a:has-text('Share'), button:has-text('Share')").first
    share_btn.scroll_into_view_if_needed()
    share_btn.click()

    pub_btn = page.get_by_text("Publish", exact=True).last
    pub_btn.wait_for(state="visible", timeout=12000)
    with page.expect_response(
        lambda r: "/resourceajax/publish" in r.url and r.status == 200,
        timeout=25000,
    ):
        pub_btn.click()

    try:
        page.get_by_role("heading", name="All done").wait_for(state="visible", timeout=10000)
    except Exception:
        pass

    return act_id, resource_url


def record_quiz_in_map(
    wmap: Dict[str, Any],
    act_id: str,
    resource_url: str,
    quiz_title: str,
    folder_id: Optional[str],
    folder_name: str,
    map_key: Optional[str] = None,
    kb_key: Optional[str] = None,
) -> None:
    """Menyimpan kuis baru ke dictionary `wmap` dan langsung menulis ke `wordwall_links_map.json`."""
    if map_key and kb_key:
        wmap.setdefault(map_key, {})[kb_key] = resource_url

    norm_k = re.sub(r"[^a-z0-9]+", "", quiz_title.lower())
    wmap.setdefault("by_norm_key", {})[norm_k] = resource_url

    items = wmap.setdefault("items", [])
    existing_ids = {str(it.get("id")) for it in items}
    if str(act_id) not in existing_ids:
        items.append(
            {
                "id": str(act_id),
                "folder": folder_name or str(folder_id or "Root"),
                "folder_id": str(folder_id or ""),
                "title": quiz_title,
                "url": resource_url,
            }
        )

    with open(WORDWALL_MAP_PATH, "w", encoding="utf-8") as wf:
        json.dump(wmap, wf, ensure_ascii=False, indent=2)


def create_wordwall_gameshow_quiz_headless(
    topic_or_filename: str,
    storage_state_path: Optional[str] = None,
) -> Optional[str]:
    """
    Membuat 1 Gameshow Quiz AI (25 soal mudah dengan 4 pilihan jawaban sesuai topik) secara otomatis
    menggunakan Playwright Headless jika sesi login Wordwall tersedia.
    """
    state_file, is_temp = resolve_storage_state_file(storage_state_path)
    if not state_file:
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

    folder_id, quiz_title, map_key, kb_key = determine_wordwall_target_folder_id(topic_or_filename, wmap)
    ai_prompt = f"25 soal mudah dengan 4 pilihan jawaban sesuai topik {quiz_title}"

    created_url = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                storage_state=state_file,
                viewport={"width": 1366, "height": 900},
            )
            page = context.new_page()
            act_id, res_or_err = create_one_quiz_on_page(page, folder_id, quiz_title, ai_prompt)
            if act_id and res_or_err and res_or_err.startswith("https://"):
                created_url = res_or_err
                record_quiz_in_map(
                    wmap=wmap,
                    act_id=act_id,
                    resource_url=created_url,
                    quiz_title=quiz_title,
                    folder_id=folder_id,
                    folder_name=str(folder_id or "Root"),
                    map_key=map_key,
                    kb_key=kb_key,
                )
            else:
                print(f"[INFO WORDWALL HEADLESS] Gagal membuat kuis: {res_or_err}")
            browser.close()
    except Exception as e:
        print(f"[INFO WORDWALL HEADLESS] {e}")
    finally:
        if is_temp and state_file and os.path.exists(state_file):
            try:
                os.remove(state_file)
            except OSError:
                pass

    return created_url
