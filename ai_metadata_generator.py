"""
Modul AI Transkripsi, Metadata Islami Viral (Sesuai Kebijakan YouTube),
Timeline Otomatis, Klasifikasi Playlist Kelas PAI, dan Terjemahan Multi-Bahasa Global.
Menggunakan kombinasi:
1. Faster-Whisper (lokal di Cloud VM, bebas error 503, akurasi timestamp tinggi untuk subtitle Mala's Handwriting)
2. Gemini API (gemini-3.6-flash, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-3.8-flash)
   untuk menyusun Judul, Deskripsi 3 Paragraf Islami, Timeline, Hashtag, & Terjemahan 10 Bahasa.
"""

import os
import re
import time
import json
import subprocess
from typing import Dict, Any, List, Optional

from yt_agent_quality import (
    get_yt_title_formulas_prompt_hint,
    humanize_localizations_map,
    humanize_narrative_paragraphs,
    sanitize_and_check_youtube_title,
    sanitize_and_trim_youtube_tags,
    sanitize_youtube_description,
    validate_and_fix_seo_chapters,
)


WORDWALL_TEACHER_PROFILE_URL = "https://wordwall.net/teacher/35799213"
_WORDWALL_MAP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wordwall_links_map.json")


def _slugify_wordwall_title(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return s[:80]


def _append_slug_if_available(url: str, wmap: Dict[str, Any]) -> str:
    """
    Memformat link Wordwall menjadi bentuk lengkap yang mudah dibaca penonton, contoh:
    `https://wordwall.net/resource/125066107/fikih-mi-kelas-1-bab-1-rukun-islam`
    """
    if not url or "/resource/" not in url:
        return ""
    m = re.search(r"/resource/(\d+)", url)
    if not m:
        return ""
    rid = m.group(1)
    base = f"https://wordwall.net/resource/{rid}"
    for it in wmap.get("items", []):
        if str(it.get("id", "")) == rid and it.get("title"):
            slug = _slugify_wordwall_title(it["title"])
            if slug:
                return f"{base}/{slug}"
    return base


def get_matching_wordwall_quiz_url(topic_or_title: str) -> str:
    """
    Sesuai instruksi tegas pengguna (10 Desember 2026):
    - HANYA mengembalikan link spesifik `https://wordwall.net/resource/<id>/<slug>` yang BENAR-BENAR
      sesuai dengan pembahasan topik/kelas/bab video tersebut (contoh:
      `https://wordwall.net/resource/125066107/fikih-mi-kelas-1-bab-1-rukun-islam`).
    - TIDAK PERNAH mengembalikan link umum `https://wordwall.net/teacher/35799213`!
    - TIDAK PERNAH mencocokkan sembarangan lintas mata pelajaran atau lintas bagian kitab!
    - Jika topik video belum memiliki kuis Wordwall khususnya, mengembalikan string kosong `""`
      sehingga blok link Wordwall tidak dipasang sementara waktu.
    """
    if not os.path.exists(_WORDWALL_MAP_FILE):
        return ""
    try:
        with open(_WORDWALL_MAP_FILE, "r", encoding="utf-8") as f:
            wmap = json.load(f)
        raw = (topic_or_title or "").strip()
        if not raw:
            return ""
        low = raw.lower()

        # 1. Cek ketat Mata Pelajaran Madrasah & PAI K13 per (Kelas, Bab)
        #    Jika teridentifikasi sebagai mapel ini, WAJIB cocok (kelas, bab) atau return "" (jangan salah cocok ke mapel lain!)
        subj_checks = [
            ("fikih_kelas_bab", r"\bfi(?:k|q)ih\b"),
            ("akidah_kelas_bab", r"\bakidah\s+akhlak\b"),
            ("quran_hadis_kelas_bab", r"\bal[- ]?qur.?an\s+hadis\b"),
            ("ski_kelas_bab", r"\b(?:ski|sejarah\s+kebudayaan\s+islam)\b"),
            ("pai_k13_kelas_bab", r"\bpai\s*k13\b"),
        ]
        for map_key, s_rx in subj_checks:
            if re.search(s_rx, low) and "kitab " not in low:
                m_k = re.search(
                    r"(?:kelas\s*|fi[kq]ih\s*|akhlak\s*|hadis\s*|ski\s*|k13\s*|mi\s*|mts\s*|ma\s*)(\d{1,2})\b",
                    low,
                )
                m_b = re.search(r"\bbab\s*(\d{1,2})\b", low)
                if m_k and m_b:
                    kb_key = f"{int(m_k.group(1))}_{int(m_b.group(1))}"
                    found = wmap.get(map_key, {}).get(kb_key, "")
                    return _append_slug_if_available(found, wmap) if found else ""
                return ""

        # 2. Cek ketat PAI / PAIBP Kelas X Bab Y
        if re.search(r"\b(?:pai|paibp)\b", low) and "kitab " not in low:
            m_pai = re.search(r"\b(?:pai|paibp)\b.*?\b(?:kelas\s*|k13\s*)?(\d{1,2})\b.*?\bbab\s*(\d{1,2})\b", low)
            if m_pai:
                pk_key = f"{int(m_pai.group(1))}_{int(m_pai.group(2))}"
                found = wmap.get("pai_kelas_bab", {}).get(pk_key, "")
                return _append_slug_if_available(found, wmap) if found else ""
            return ""

        # 3. Cek ketat Kajian Kitab — WAJIB cocok nama kitab + nomor bagian persis!
        if "kitab " in low or any(
            k in low
            for k in (
                "bidayatul hidayah",
                "fathul qarib",
                "fathul qorib",
                "shafwah az-zubad",
                "jawharatut tauhid",
                "maulid al-barzanji",
                "mukhtarul ahadits",
                "tafsir al-munir",
            )
        ):
            m_bag = re.search(r"\bbagian\s*(?:ke[-\s]*)?(\d{1,3})\b", low)
            if m_bag:
                b_num = int(m_bag.group(1))
                kmap = wmap.get("kitab_map", {})
                if "bidayatul hidayah" in low and f"bidayatulhidayah_{b_num}" in kmap:
                    return _append_slug_if_available(kmap[f"bidayatulhidayah_{b_num}"], wmap)
                if ("fathul qarib" in low or "fathul qorib" in low) and f"fathulqarib_{b_num}" in kmap:
                    return _append_slug_if_available(kmap[f"fathulqarib_{b_num}"], wmap)
            return ""

        # 4. Cek pencocokan persis judul ternormalisasi (by_norm_key)
        norm_t = re.sub(r"[^a-z0-9]+", "", low)
        by_norm = wmap.get("by_norm_key", {})
        if norm_t and norm_t in by_norm:
            return _append_slug_if_available(by_norm[norm_t], wmap)

        # 5. Cek pencocokan persis Surat Al-Qur'an (misal "Tafsir Surat Al-Ikhlas" -> kuis Surat Al-Ikhlas di folder Al-Qur'an)
        m_surah = re.search(r"\b(?:surat|surah|qs\.?)\s+([a-z][a-z'\-\s]{2,28})", low)
        if m_surah:
            s_name = re.sub(r"\s+(?:ayat|bagian|part|tafsir|asy|sya).*$", "", m_surah.group(1)).strip()
            s_norm = re.sub(r"[^a-z0-9]+", "", s_name)
            if len(s_norm) >= 4:
                for it in wmap.get("items", []):
                    folder_low = str(it.get("folder", "")).lower()
                    if "qur" not in folder_low:
                        continue
                    it_norm = re.sub(r"[^a-z0-9]+", "", str(it.get("title", "")).lower())
                    if s_norm in it_norm and "ayat" not in low:
                        return _append_slug_if_available(it.get("url", ""), wmap)
    except Exception:
        pass
    return ""


def strip_generic_wordwall_from_description(desc: str, specific_quiz_url: str = "") -> str:
    """
    Membersihkan link profil umum `https://wordwall.net/teacher/35799213` dari deskripsi video lama:
    - Jika `specific_quiz_url` (/resource/<id>) tersedia -> ganti langsung URL umumnya ke URL spesifik!
    - Jika `specific_quiz_url` kosong -> hapus blok Wordwall umum beserta ajakan 'skor Kuis Wordwall-mu'
      tanpa merusak paragraf deskripsi, Buku Mengaji, maupun donasi.
    """
    if not desc or "wordwall.net/teacher/35799213" not in desc.lower():
        return desc

    if specific_quiz_url and "/resource/" in specific_quiz_url:
        return re.sub(
            r"https?://wordwall\.net/teacher/35799213/?",
            specific_quiz_url,
            desc,
            flags=re.IGNORECASE,
        )

    # Hapus seluruh blok '🎮 UJI PEMAHAMANMU ... wordwall.net/teacher/35799213 ...' sampai garis pemisah berikutnya
    cleaned = re.sub(
        r"(?:━+\s*\n)?🎮\s*UJI PEMAHAMANMU[\s\S]*?wordwall\.net/teacher/35799213[\s\S]*?(?=\n━+\s*\n📖|\n📖|\n━+\s*\n🤝|\n\n|$)",
        "",
        desc,
        flags=re.IGNORECASE,
    )
    # Bersihkan sisa baris tunggal jika format berbeda (misal terjemahan di localizations)
    cleaned = re.sub(r"^.*wordwall\.net/teacher/35799213.*$\n?", "", cleaned, flags=re.IGNORECASE | re.MULTILINE)
    # Bersihkan frasa '& skor Kuis Wordwall-mu' di kalimat pembuka jika tidak ada kuisnya
    cleaned = re.sub(r"\s*&\s*skor\s+Kuis\s+Wordwall-mu", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned


GAME_EDUKASI_WEB_URL = "https://bkab-game-edukasi.pages.dev/"
GAME_EDUKASI_LYNK_URL = "https://lynk.id/islamick1"


def get_islamic_k1_promo_and_donation_block(topic_title: str = "", wordwall_url: str = "") -> str:
    """
    Blok Resmi Interaksi Penonton + Kuis Interaktif Wordwall (HANYA jika ada link kuis spesifik `/resource/<id>`,
    TIDAK PERNAH menggunakan link umum `wordwall.net/teacher/35799213`)
    + Website Game Edukasi Islamic K1 (utama: https://bkab-game-edukasi.pages.dev/ | akses paket: https://lynk.id/islamick1)
    + Promosi Buku Catatan Materi & Aktivitas Perkembangan Mengaji (Jilid 1, 2, 3)
    + Donasi Yayasan Bekal Kebaikan Anak Bangsa.
    """
    quiz_url = wordwall_url if (wordwall_url and "/resource/" in wordwall_url) else get_matching_wordwall_quiz_url(topic_title)
    clean_t = re.sub(r"\s*#shorts\b.*$", "", (topic_title or "materi video ini"), flags=re.IGNORECASE).strip()

    wordwall_section = ""
    if quiz_url and "/resource/" in quiz_url:
        wordwall_section = (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "🎮 UJI PEMAHAMANMU — MAINKAN GAME KUIS INTERAKTIF (WORDWALL 25 SOAL):\n"
            f"Sudah menyimak pembahasan {clean_t[:70]} sampai selesai? Yuk uji pemahamanmu lewat Gameshow Quiz (25 Soal Pilihan Ganda) di bawah ini:\n"
            f"👉 Klik untuk Main Kuis Wordwall: {quiz_url}\n"
            "📝 Yuk berlatih bersama:\n"
            "1. Mainkan kuisnya sampai selesai untuk menguji pemahaman materi ini!\n"
            "2. Bagikan skor hasil latihanmu atau hikmah yang kamu pelajari di kolom komentar agar kita bisa belajar bersama!\n"
        )

    game_edukasi_section = (
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "🕹️ COBA GAME EDUKASI ISLAMIC K1:\n"
        "Yuk uji pemahaman & belajar sambil bermain di Website Game Edukasi Islamic K1!\n"
        f"🌐 Mainkan langsung: {GAME_EDUKASI_WEB_URL}\n"
        f"🛒 Info & akses paket lengkap: {GAME_EDUKASI_LYNK_URL}\n"
    )

    return (
        f"{wordwall_section}"
        f"{game_edukasi_section}"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "📖 MILIKI BUKU CATATAN MATERI & AKTIVITAS PERKEMBANGAN MENGAJI:\n"
        "Islamic Studies - Buku Catatan Materi & Aktivitas Perkembangan Mengaji\n"
        "Bantu anak & santri belajar mengaji lebih terarah, rapi, dan semangat setiap hari! Pesan langsung melalui link resmi berikut:\n"
        "📗 Jilid 1 : https://id.shp.ee/oQa2tEh\n"
        "📘 Jilid 2 : https://id.shp.ee/Cpwj7ZA\n"
        "📙 Jilid 3 : https://id.shp.ee/xgWDkq5\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "🤝 DUKUNG DAKWAH & TEBAR KEBAIKAN:\n"
        "Teman teman, apakah kalian terbantu dengan video ini? Dukung kami dengan berdonasi di Yayasan Bekal Kebaikan Anak Bangsa, agar kami dapat terus menebar kebaikan bagi sesama. Dukungan kalian sangat berarti bagi kami.\n"
        "Silahkan klik : https://linktr.ee/bekalkebaikan. Jazakallah. Terima Kasih.\n\n"
        "Tim Islamic K1\n"
        "Instagram : https://www.instagram.com/islamic_k1\n"
        "YouTube : https://www.youtube.com/@islamick1832\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def extract_compressed_audio(video_path: str, audio_output_path: str, max_duration: float) -> str:
    """
    Mengekstrak audio MP3 ringan (mono, 16kHz, 32kbps) dari video yang sudah dipotong 4 detik terakhir.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-t", f"{max_duration:.2f}",
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-b:a", "32k",
        audio_output_path,
    ]
    subprocess.run(cmd, check=True)
    return audio_output_path


def transcribe_audio_with_whisper(audio_path: str, max_duration: float) -> List[Dict[str, Any]]:
    """
    Mentranskripsikan audio menggunakan Faster-Whisper (CPU int8) secara lokal di Cloud Runner
    agar menghasilkan timestamp subtitle per kalimat pendek yang sangat akurat dan bebas limit API.
    """
    from faster_whisper import WhisperModel

    print("[WHISPER] Memulai transkripsi audio untuk subtitle Mala's Handwriting...")
    model = WhisperModel("base", device="cpu", compute_type="int8")
    segments_gen, _ = model.transcribe(
        audio_path,
        language="id",
        beam_size=3,
        vad_filter=True,
        word_timestamps=False,
    )

    transcript_segments: List[Dict[str, Any]] = []
    for seg in segments_gen:
        start_s = float(seg.start)
        end_s = min(float(seg.end), max_duration)
        if start_s >= max_duration:
            break
        text = seg.text.strip()
        if not text:
            continue
        # Jika kalimat terlalu panjang (> 14 kata), bagi menjadi 2 bagian agar tetap kecil & rapi di tengah bawah
        words = text.split()
        if len(words) > 14:
            mid = len(words) // 2
            mid_time = start_s + (end_s - start_s) * 0.5
            transcript_segments.append({"start": round(start_s, 2), "end": round(mid_time, 2), "text": " ".join(words[:mid])})
            transcript_segments.append({"start": round(mid_time, 2), "end": round(end_s, 2), "text": " ".join(words[mid:])})
        else:
            transcript_segments.append({"start": round(start_s, 2), "end": round(end_s, 2), "text": text})

    print(f"[WHISPER] Selesai! Dihasilkan {len(transcript_segments)} baris subtitle.")
    return transcript_segments


def validate_youtube_timeline(chapters: List[Dict[str, Any]], total_duration: float) -> str:
    """
    Memastikan format Timeline/Chapters 100% mematuhi syarat resmi YouTube (`yt-seo` / `seocheck.py`):
    1. Chapter pertama WAJIB 00:00.
    2. Minimal ada 3 chapter (untuk durasi >= 30 detik).
    3. Jarak antar chapter minimal 10 detik, berurutan naik, dan chapter terakhir >= 10 detik sebelum akhir video.
    """
    return validate_and_fix_seo_chapters(chapters, total_duration)


def build_fallback_metadata(
    original_filename: str,
    trimmed_duration: float,
    transcript_segments: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Cadangan otomatis jika seluruh server Gemini sedang mengalami gangguan 503 serentak,
    sehingga proses upload ke YouTube tetap berjalan tanpa pernah gagal.
    """
    clean_title = os.path.splitext(original_filename)[0].replace("_", " ").strip()
    is_long = trimmed_duration > 1200.0
    num_chapters = 14 if is_long else 6
    step = max(30, int(trimmed_duration // num_chapters))

    chapters = [{"time_seconds": 0, "title": f"Pembukaan & Pengantar: {clean_title}"}]
    for i in range(1, num_chapters):
        t_sec = i * step
        if t_sec >= trimmed_duration - 15:
            break
        # Cari teks transkrip terdekat dengan waktu t_sec
        sample_topic = f"Pembahasan Bagian {i}"
        for seg in transcript_segments:
            if seg["start"] >= t_sec:
                words = seg["text"].split()[:6]
                if len(words) >= 3:
                    sample_topic = " ".join(words).capitalize()
                break
        chapters.append({"time_seconds": t_sec, "title": sample_topic})

    paragraphs = [
        f"Assalamu'alaikum Warahmatullahi Wabarakatuh.\nSelamat datang kembali di channel Islamic K1, sahabat belajar dan inspirasi kebaikan untuk seluruh keluarga Muslim. Pada kesempatan penuh berkah ini, kita akan menyimak pembahasan mendalam mengenai {clean_title} yang disajikan secara ringkas, jelas, dan mudah dipahami.",
        f"Di dalam video {clean_title} ini, kita mempelajari berbagai konsep penting, dalil, serta hikmah aplikatif yang dapat langsung diterapkan dalam kehidupan sehari-hari. Materi ini sangat cocok disimak bersama keluarga tercinta maupun sebagai pendamping belajar Pendidikan Agama Islam dan Budi Pekerti.",
        "Semoga ilmu yang kita pelajari hari ini menjadi amal jariyah dan membawa keberkahan bagi keluarga kita di dunia maupun di akhirat. Jangan lupa klik tombol Subscribe, Like, dan bagikan video channel Islamic K1 ini kepada keluarga dan sahabat lainnya.\nWassalamu'alaikum Warahmatullahi Wabarakatuh.",
    ]

    localizations = {}
    try:
        from deep_translator import GoogleTranslator

        base_desc = "\n\n".join(paragraphs)
        for lang_code in ["en", "ar", "ms", "tr", "ur", "fr", "de", "es", "ru"]:
            try:
                tr_title = GoogleTranslator(source="id", target=lang_code).translate(clean_title)[:95]
                tr_desc = GoogleTranslator(source="id", target=lang_code).translate(base_desc)[:4500]
                localizations[lang_code] = {"title": tr_title, "description": tr_desc}
            except Exception:
                pass
    except Exception:
        pass

    return {
        "title": f"{clean_title} | Kajian & Materi PAI Keluarga Muslim"[:95],
        "thumbnail_hook": clean_title.upper()[:40],
        "thumbnail_badge": "ISLAMIC K1 • KELUARGA MUSLIM",
        "description_paragraphs": paragraphs,
        "chapters": chapters,
        "hashtags": ["#IslamicK1", "#KeluargaMuslim", "#PendidikanAgamaIslam", "#KajianIslam", "#BelajarIslam", "#PAI"],
        "tags": ["Islamic K1", "Keluarga Muslim", "Pendidikan Agama Islam", clean_title[:50], "Kajian Islam"],
        "playlist_name": "Kajian Keluarga Muslim",
        "recommended_publish_slot": "MALAM",
        "localizations": localizations,
    }


def analyze_video_with_gemini(
    video_path: str,
    trimmed_duration: float,
    original_filename: str,
    gemini_api_key: str,
    shorts_general_mode: bool = False,
) -> Dict[str, Any]:
    """
    1. Transkripsi audio presisi tinggi dengan Faster-Whisper untuk subtitle Mala's Handwriting.
    2. Analisis teks transkrip dengan Gemini (menggunakan model-model yang aktif & cepat:
       gemini-3.6-flash, gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-flash-lite-latest)
       untuk menghasilkan Judul, Deskripsi, Timeline, Hashtag, Playlist, & Terjemahan 10 Bahasa.
       Jika `shorts_general_mode=True` (khusus folder `07_Antrian_Shorts_3_Menit`):
       - Deskripsi disesuaikan dengan topik umum/hiburan (mainan, karakter pahlawan, review, dll.)
       - TANPA Wordwall dan TANPA blok promosi Buku Mengaji Jilid 1-3.
    """
    temp_audio = video_path + ".temp_audio.mp3"
    extract_compressed_audio(video_path, temp_audio, trimmed_duration)

    # 1. Transkripsi menggunakan Faster-Whisper
    transcript_segments = transcribe_audio_with_whisper(temp_audio, trimmed_duration)
    if os.path.exists(temp_audio):
        os.remove(temp_audio)

    # Ringkas transkrip per 15-20 detik untuk dikirim sebagai teks ringan ke Gemini
    sampled_lines = []
    last_t = -20.0
    for seg in transcript_segments:
        if seg["start"] - last_t >= 12.0 or len(sampled_lines) < 20:
            m_sec = int(seg["start"])
            sampled_lines.append(f"[{m_sec // 60:02d}:{m_sec % 60:02d} ({m_sec}s)] {seg['text']}")
            last_t = seg["start"]
    transcript_summary_text = "\n".join(sampled_lines[:180])

    is_long_video = trimmed_duration > 1200.0  # > 20 menit (1200 detik)
    timeline_instruction = (
        "Karena durasi video LEBIH DARI 20 MENIT, buat daftar `chapters` yang SANGAT LENGKAP DAN MENDETAIL "
        "(minimal 12 hingga 22 titik waktu/chapter yang merinci setiap sub-topik pembahasan)."
        if is_long_video
        else "Karena durasi video KURANG DARI 20 MENIT, buat daftar `chapters` dengan detail STANDAR "
             "(6 hingga 9 titik waktu/chapter utama)."
    )

    if shorts_general_mode:
        clean_orig_title = os.path.splitext(original_filename)[0].strip()
        clean_orig_title = re.sub(r"\s*\(\d+\)\s*$", "", clean_orig_title).strip()
        readable_topic = re.sub(r"[-_;]+", " ", clean_orig_title)
        readable_topic = re.sub(r"\s+", " ", readable_topic).strip()
        yt_title_hint = get_yt_title_formulas_prompt_hint()
        prompt = f"""
Anda adalah pakar strategi konten YouTube Shorts kreatif untuk channel **Islamic K1** (https://www.youtube.com/@islamick1832).
Video Shorts ini membahas topik santai/hiburan/koleksi seperti **mainan, karakter pahlawan, superhero, action figure, teknologi keren, cerita karakter, atau topik populer** sesuai isi video.
Nama file referensi topik: "{readable_topic}"
Durasi video: {trimmed_duration:.1f} detik.

Berikut adalah transkrip ber-timestamp dari isi video tersebut:
{transcript_summary_text}

{yt_title_hint}

TUGAS ANDA (Kembalikan HANYA dalam format JSON valid sesuai skema):
1. `title`: Buat judul YouTube Shorts bahasa Indonesia yang SANGAT MENARIK, seru, memancing rasa ingin tahu (CTR tinggi agar penonton menonton sampai habis), natural, jujur sesuai isi video, TANPA tanda hubung slug seperti `-` atau `;` dari nama file, maksimal 82 karakter, TANPA menulis `#Shorts` (sistem akan menambahkan `#Shorts` otomatis di akhir).
   Contoh gaya judul yang bagus:
   - "Rahasia Partikel Pym Ant-Man: Kok Bisa Mengecil Sekecil Semut?"
   - "Vibranium vs Adamantium vs Uru: Logam Mana yang Paling Kuat di Marvel?"
   - "Jenius! Begini Cara Kerja Web Shooter Spider-Man Menembakkan Jaring Super Kuat"
2. `thumbnail_hook`: Teks singkat 3-5 kata yang seru sesuai topik video.
3. `thumbnail_badge`: Kategori singkat 2-3 kata (contoh: "SHORTS • MAINAN & PAHLAWAN").
4. `description_paragraphs`: Buat 2 hingga 3 paragraf deskripsi berbahasa Indonesia yang santai, seru, ramah keluarga, dan 100% relevan dengan topik video (mainan, karakter pahlawan, aksi, fakta menarik, dsb.):
   - JANGAN masukkan link atau ajakan Kuis Wordwall.
   - JANGAN masukkan promosi Buku Mengaji / pelajaran sekolah / donasi.
   - JANGAN menjanjikan hadiah atau apresiasi khusus apa pun.
   - Paragraf terakhir ajak penonton dengan ramah untuk Like, Subscribe, dan menuliskan karakter/mainan favorit atau request video berikutnya di kolom komentar.
5. `chapters`: Buat 2 hingga 4 titik waktu singkat (dimulai dari `time_seconds`: 0) jika durasi > 45 detik, atau cukup 1 chapter di `time_seconds`: 0.
6. `hashtags`: Buat 5 hingga 7 hashtag yang paling relevan dengan topik video (WAJIB sertakan `"#Shorts"` dan `"#IslamicK1"`, ditambah hashtag sesuai topik seperti `#Mainan`, `#KarakterPahlawan`, `#ActionFigure`, `#ReviewMainan`, dll.).
7. `tags`: Buat 10 hingga 14 kata kunci pencarian YouTube yang relevan dengan topik mainan/karakter pahlawan di video ini (total di bawah 400 karakter).
8. `playlist_name`: Nama playlist yang cocok dengan topik video (contoh: `"Shorts Mainan & Karakter Pahlawan"`).
9. `recommended_publish_slot`: `"SIANG"`.
10. `localizations`: Terjemahkan `title` yang menarik tersebut dan ringkasan deskripsi yang seru & sesuai topik video (TANPA Wordwall & TANPA Buku Mengaji) ke 9 bahasa internasional berikut:
   - `"en"`, `"ar"`, `"ms"`, `"tr"`, `"ur"`, `"fr"`, `"de"`, `"es"`, `"ru"`

Kembalikan output dalam JSON murni dengan struktur persis:
{{
  "title": "...",
  "thumbnail_hook": "...",
  "thumbnail_badge": "...",
  "description_paragraphs": ["Paragraf 1...", "Paragraf 2...", "Paragraf 3..."],
  "chapters": [{{"time_seconds": 0, "title": "..."}}],
  "hashtags": ["#Shorts", "#IslamicK1", "..."],
  "tags": ["shorts", "..."],
  "playlist_name": "Shorts Mainan & Karakter Pahlawan",
  "recommended_publish_slot": "SIANG",
  "localizations": {{
    "en": {{"title": "...", "description": "..."}},
    "ar": {{"title": "...", "description": "..."}},
    "ms": {{"title": "...", "description": "..."}},
    "tr": {{"title": "...", "description": "..."}},
    "ur": {{"title": "...", "description": "..."}},
    "fr": {{"title": "...", "description": "..."}},
    "de": {{"title": "...", "description": "..."}},
    "es": {{"title": "...", "description": "..."}},
    "ru": {{"title": "...", "description": "..."}}
  }}
}}
"""
    else:
        prompt = f"""
Anda adalah pakar strategi konten dakwah & pendidikan Islam YouTube profesional untuk channel **Islamic K1** (https://www.youtube.com/@islamick1832) dengan target audiens **Keluarga Muslim & Pelajar Muslim**.
Nama file asli dari NotebookLM: "{original_filename}"
Durasi bersih video (setelah dipotong 4 detik terakhir): {trimmed_duration:.1f} detik ({trimmed_duration/60:.1f} menit).

Berikut adalah transkrip ber-timestamp dari isi video tersebut:
{transcript_summary_text}

TUGAS ANDA (Kembalikan HANYA dalam format JSON valid sesuai skema):
1. `title`: Judul YouTube bahasa Indonesia (maksimal 75 karakter, TANPA menulis kode kelas/bab di akhir karena sistem akan otomatis menambahkan akhiran seragam seperti `I PAIBP 5 I Bab 1` atau `I Fikih 5 I Bab 1`) yang sesuai dengan topik "{original_filename}", menarik perhatian keluarga & pelajar Muslim, memancing rasa ingin tahu secara positif (CTR tinggi), jujur sesuai isi materi, Islami, dan 100% mematuhi aturan YouTube.
2. `thumbnail_hook`: Teks singkat 3-6 kata yang kuat untuk dipasang di gambar Thumbnail (contoh: "PANDUAN PUASA SUNAH & HIKMAHNYA").
3. `thumbnail_badge`: Kategori singkat 2-4 kata untuk label atas Thumbnail (contoh: "PAI KELAS 6 • ISLAMIC K1").
4. `description_paragraphs`: Buat minimal 3 paragraf deskripsi yang rapi, hangat, alami seperti tulisan manusia (`yt-human`), menginspirasi keluarga Muslim, dan tertata dengan baik:
   - Paragraf 1 WAJIB diawali dengan salam lengkap: "Assalamu'alaikum Warahmatullahi Wabarakatuh." lalu LANGSUNG sebutkan inti topik & kata kunci utama di kalimat pertama (150 karakter pertama sebelum batas `...more` YouTube, tanpa klise AI seperti "Di era modern ini" atau "Selamat datang di alur cerita").
   - Paragraf 2 berisi ulasan mendalam mengenai materi, manfaat, dan poin-poin hikmah penting yang dibahas di dalam video.
   - Paragraf 3 berisi ajakan mengamalkan ilmu dalam kehidupan sehari-hari, ajakan ramah untuk Subscribe & membagikan video channel Islamic K1, serta WAJIB diakhiri dengan doa dan salam penutup: "Wassalamu'alaikum Warahmatullahi Wabarakatuh."
5. `chapters`: {timeline_instruction}
   - Chapter pertama WAJIB dimulai pada `time_seconds`: 0.
   - Urutkan `time_seconds` secara kronologis dengan jarak minimal 10 detik antar-chapter dan pastikan tidak melebihi {max(0, int(trimmed_duration - 10))} detik.
6. `hashtags`: Buat 6 hingga 8 hashtag Islami yang paling relevan (diawali `#`, tanpa spasi, contoh: `["#IslamicK1", "#KeluargaMuslim", "#PendidikanAgamaIslam"]`). Jangan lebih dari 8 hashtag agar 100% aman dari kebijakan anti-spam YouTube.
7. `tags`: Buat 10 hingga 14 kata kunci pencarian YouTube yang relevan (total di bawah 400 karakter).
8. `playlist_name`: Jika nama file menyebutkan kelas (misal "PAI 6", "PAI 7", "PAI 8", "PAI 9"), tulis kelasnya (contoh: "PAI SD Kelas 6 (K13 & Merdeka)", "PAI SMP Kelas 7 (K13 & Merdeka)", "PAI SMP Kelas 8 (K13 & Merdeka)").
9. `recommended_publish_slot`: Pilih jam tayang utama (WIB) yang paling cocok dengan isi video agar cepat viral:
   - `"SUBUH"` (05:00 WIB - cocok untuk dzikir, Al-Quran, ibadah, puasa, amalan harian)
   - `"SIANG"` (12:00 WIB - cocok untuk fiqih praktis, muamalah, edukasi singkat)
   - `"MALAM"` (19:00 WIB - cocok untuk sejarah peradaban Islam, kisah teladan, kajian keluarga)
10. `localizations`: Terjemahkan `title` dan ringkasan deskripsi (tetap diawali & diakhiri salam Islami yang santun dalam bahasa tersebut) ke 9 bahasa internasional berikut agar video bisa diakses & dimengerti di seluruh dunia:
   - `"en"` (Inggris)
   - `"ar"` (Arab)
   - `"ms"` (Melayu)
   - `"tr"` (Turki)
   - `"ur"` (Urdu)
   - `"fr"` (Prancis)
   - `"de"` (Jerman)
   - `"es"` (Spanyol)
   - `"ru"` (Rusia)

Kembalikan output dalam JSON murni dengan struktur persis:
{{
  "title": "...",
  "thumbnail_hook": "...",
  "thumbnail_badge": "...",
  "description_paragraphs": ["Paragraf 1...", "Paragraf 2...", "Paragraf 3..."],
  "chapters": [{{"time_seconds": 0, "title": "..."}}],
  "hashtags": ["#IslamicK1", "..."],
  "tags": ["islamic k1", "..."],
  "playlist_name": "...",
  "recommended_publish_slot": "MALAM",
  "localizations": {{
    "en": {{"title": "...", "description": "..."}},
    "ar": {{"title": "...", "description": "..."}},
    "ms": {{"title": "...", "description": "..."}},
    "tr": {{"title": "...", "description": "..."}},
    "ur": {{"title": "...", "description": "..."}},
    "fr": {{"title": "...", "description": "..."}},
    "de": {{"title": "...", "description": "..."}},
    "es": {{"title": "...", "description": "..."}},
    "ru": {{"title": "...", "description": "..."}}
  }}
}}
"""

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=gemini_api_key,
        http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
    )
    data = None
    candidate_models = [
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
    for model_name in candidate_models:
        try:
            print(f"[AI] Menyusun metadata & terjemahan 10 bahasa dengan model {model_name}...")
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3,
                ),
            )
            data = json.loads(response.text)
            print(f"[AI] Berhasil menyusun metadata dengan model {model_name}!")
            break
        except Exception as e:
            print(f"[AI] Model {model_name} sibuk ({str(e)[:100]}), mencoba model berikutnya...")
            time.sleep(1)

    if not data:
        try:
            import urllib.request

            print("[AI] Menyusun metadata & terjemahan 10 bahasa via Free AI Cloud...")
            poll_payload = {
                "model": "openai",
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an expert Indonesian Islamic YouTube SEO strategist. Always respond with valid JSON matching the requested schema.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.3,
            }
            req = urllib.request.Request(
                "https://text.pollinations.ai/openai",
                data=json.dumps(poll_payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            )
            resp_raw = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
            resp_obj = json.loads(resp_raw)
            content_str = (
                resp_obj.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
                .strip()
            )
            content_str = re.sub(r"^```(?:json)?\s*", "", content_str)
            content_str = re.sub(r"\s*```$", "", content_str)
            parsed_poll = json.loads(content_str)
            if parsed_poll.get("title"):
                data = parsed_poll
                print("[AI] Berhasil menyusun metadata & terjemahan 10 bahasa via Free AI Cloud!")
        except Exception as poll_err:
            print(f"[AI] Free AI Cloud sibuk ({str(poll_err)[:100]}), beralih ke generator cadangan...")

    if not data:
        print("[AI] Menggunakan generator metadata cadangan karena semua model sedang penuh...")
        if shorts_general_mode:
            clean_orig_title = os.path.splitext(original_filename)[0].strip()
            clean_orig_title = re.sub(r"\s*\(\d+\)\s*$", "", clean_orig_title).strip()
            data = {
                "title": clean_orig_title[:100],
                "thumbnail_hook": clean_orig_title[:45].upper(),
                "thumbnail_badge": "SHORTS • MAINAN & PAHLAWAN",
                "description_paragraphs": [
                    f"Yuk simak keseruan {clean_orig_title} di video Shorts kali ini! Kita bahas berbagai hal menarik seputar mainan, karakter pahlawan, dan cerita seru lainnya.",
                    "Jangan lupa klik Like, Subscribe, dan tulis di kolom komentar karakter atau mainan apa lagi yang ingin kamu lihat di video berikutnya!",
                ],
                "chapters": [{"time_seconds": 0, "title": clean_orig_title[:50]}],
                "hashtags": ["#Shorts", "#IslamicK1", "#Mainan", "#KarakterPahlawan"],
                "tags": ["Shorts", "YouTubeShorts", "Mainan", "Karakter Pahlawan", "IslamicK1"],
                "playlist_name": "Shorts Mainan & Karakter Pahlawan",
                "recommended_publish_slot": "SIANG",
                "localizations": {},
            }
        else:
            data = build_fallback_metadata(original_filename, trimmed_duration, transcript_segments)

    data["transcript_segments"] = transcript_segments

    if shorts_general_mode:
        clean_orig_title = os.path.splitext(original_filename)[0].strip()
        clean_orig_title = re.sub(r"\s*\(\d+\)\s*$", "", clean_orig_title).strip()
        readable_topic = re.sub(r"[-_;]+", " ", clean_orig_title)
        readable_topic = re.sub(r"\s+", " ", readable_topic).strip()
        ai_gen_title = str(data.get("title") or "").strip()
        ai_gen_title = re.sub(r"\s*#shorts\b.*$", "", ai_gen_title, flags=re.IGNORECASE).strip()
        if not ai_gen_title or len(ai_gen_title) < 8 or "-" in ai_gen_title and " " not in ai_gen_title:
            ai_gen_title = f"Fakta Seru {readable_topic.title()} yang Jarang Diketahui!"
        ai_gen_title = sanitize_and_check_youtube_title(ai_gen_title, is_ai_shorts=True)
        data["title"] = ai_gen_title[:88]

        paragraphs = humanize_narrative_paragraphs(data.get("description_paragraphs", []), lang="id")
        if not paragraphs or len(paragraphs) < 2:
            paragraphs = [
                f"Yuk simak keseruan {readable_topic} di video Shorts kali ini! Kita bahas hal-hal menarik seputar karakter, mainan, dan cerita seru yang bikin penasaran.",
                "Jangan lupa klik Like, Subscribe, dan bagikan ke teman-temanmu kalau suka konten seperti ini!",
            ]

        hashtags = data.get("hashtags", ["#Shorts", "#IslamicK1", "#Mainan", "#KarakterPahlawan"])[:7]
        if not any(h.lower() == "#shorts" for h in hashtags):
            hashtags.insert(0, "#Shorts")
        if not any(h.lower() == "#islamick1" for h in hashtags):
            hashtags.append("#IslamicK1")
        hashtags_str = " ".join(hashtags[:8])

        call_to_comment_top = (
            f"💬 Menurutmu bagaimana tentang {ai_gen_title[:65]}? "
            f"Tulis pendapatmu atau request karakter/mainan favoritmu di kolom komentar! 👇"
        )
        body_desc = "\n\n".join(paragraphs)
        full_description = sanitize_youtube_description(
            f"{call_to_comment_top}\n\n{body_desc}\n\n"
            f"🕹️ Yuk coba Game Edukasi Islamic K1!\n"
            f"🌐 Mainkan langsung: {GAME_EDUKASI_WEB_URL}\n"
            f"🛒 Info & akses lengkap: {GAME_EDUKASI_LYNK_URL}\n\n"
            f"{hashtags_str}",
            max_len=4900,
        )
        timeline_str = ""
        data["tags"] = sanitize_and_trim_youtube_tags(
            data.get("tags", ["Shorts", "YouTubeShorts", "Mainan", "Karakter Pahlawan", "IslamicK1"])
        )
    else:
        paragraphs = humanize_narrative_paragraphs(data.get("description_paragraphs", []), lang="id")
        if len(paragraphs) < 3:
            paragraphs = [
                "Assalamu'alaikum Warahmatullahi Wabarakatuh.\nSelamat datang kembali di channel Islamic K1, ruang belajar dan inspirasi penuh berkah untuk keluarga Muslim.",
                "Pada video kali ini, kita bersama-sama menyimak pembahasan penting yang insyaAllah sangat bermanfaat untuk menambah ilmu, keimanan, dan ketakwaan keluarga kita.",
                "Semoga ilmu yang disampaikan membawa keberkahan dunia dan akhirat. Jangan lupa klik Subscribe dan bagikan kebaikan ini kepada keluarga tercinta. Wassalamu'alaikum Warahmatullahi Wabarakatuh.",
            ]

        if "assalamu" not in paragraphs[0].lower():
            paragraphs[0] = "Assalamu'alaikum Warahmatullahi Wabarakatuh.\n\n" + paragraphs[0]
        if "wassalamu" not in paragraphs[-1].lower() and "assalamu" not in paragraphs[-1].lower():
            paragraphs[-1] = paragraphs[-1] + "\n\nWassalamu'alaikum Warahmatullahi Wabarakatuh."

        timeline_str = validate_youtube_timeline(data.get("chapters", []), trimmed_duration)
        hashtags = data.get("hashtags", ["#IslamicK1", "#KeluargaMuslim", "#KajianIslam"])[:8]
        hashtags_str = " ".join(hashtags)

        opening_and_body = "\n\n".join(paragraphs[:-1])
        closing_paragraph = paragraphs[-1]

        matched_ww = get_matching_wordwall_quiz_url(data.get("title") or original_filename)
        promo_block = get_islamic_k1_promo_and_donation_block(
            topic_title=data.get("title") or original_filename,
            wordwall_url=matched_ww,
        )
        clean_topic_q = re.sub(r"\s*#shorts\b.*$", "", str(data.get("title") or original_filename), flags=re.IGNORECASE).strip()
        if matched_ww:
            call_to_comment_top = (
                f"💬 PERTANYAAN & TANTANGAN HARI INI: Apa hikmah terbesar yang kamu dapatkan dari pembahasan {clean_topic_q[:65]} ini? "
                f"Yuk tulis jawabanmu & skor Kuis Wordwall-mu di kolom komentar! 👇"
            )
        else:
            call_to_comment_top = (
                f"💬 PERTANYAAN & DISKUSI HARI INI: Apa hikmah terbesar yang kamu dapatkan dari pembahasan {clean_topic_q[:65]} ini? "
                f"Yuk tulis jawabanmu di kolom komentar! 👇"
            )

        timeline_section = (
            f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📌 TIMELINE / CHAPTER PEMBAHASAN:\n"
            f"{timeline_str}\n"
            if timeline_str
            else ""
        )
        full_description = sanitize_youtube_description(
            f"{call_to_comment_top}\n\n"
            f"{opening_and_body}\n\n"
            f"{timeline_section}"
            f"{promo_block}\n\n"
            f"{closing_paragraph}\n\n"
            f"{hashtags_str}",
            max_len=4900,
        )
        data["tags"] = sanitize_and_trim_youtube_tags(
            data.get("tags", ["Islamic K1", "Keluarga Muslim", "Pendidikan Agama Islam", "Kajian Islam"])
        )

    data["full_description"] = full_description
    data["timeline_text"] = timeline_str

    # Pastikan 10 bahasa global (id + 9 bahasa internasional) SELALU terisi penuh untuk Judul & Deskripsi
    locs = data.get("localizations") or {}
    target_langs = ["en", "ar", "ms", "tr", "ur", "fr", "de", "es", "ru"]
    missing_langs = [lg for lg in target_langs if lg not in locs or not locs[lg].get("title")]
    if missing_langs:
        try:
            from deep_translator import GoogleTranslator
            base_t = data.get("title", original_filename)
            for lg in missing_langs:
                try:
                    tr_t = GoogleTranslator(source="id", target=lg).translate(base_t)[:95]
                    tr_d = GoogleTranslator(source="id", target=lg).translate(full_description[:3500])[:4800]
                    locs[lg] = {"title": tr_t, "description": tr_d}
                except Exception:
                    pass
        except Exception:
            pass
    data["localizations"] = humanize_localizations_map(locs, is_ai_shorts=shorts_general_mode)
    return data


def generate_complete_metadata_from_title_or_image(
    title_or_filename: str,
    duration: float,
    gemini_api_key: str,
    image_path: str = "",
    is_shorts: bool = False,
) -> Dict[str, Any]:
    """
    Menyusun paket Metadata YouTube Lengkap (Judul, Deskripsi 3 Paragraf + Salam + Blok Buku Mengaji Jilid 1-3 & Donasi,
    Timeline/Chapters, Hashtags, Tags, Playlist, dan Terjemahan 10 Bahasa Dunia) dari:
    - Gambar yang diunggah ke folder `05_Antrian_Gambar_Shorts` (menggunakan Gemini Vision jika ada image_path), ATAU
    - Judul video lama di channel Islamic K1 yang belum memiliki deskripsi lengkap.
    """
    clean_base = os.path.splitext(title_or_filename)[0]
    clean_base = re.sub(r"[_\-]+", " ", clean_base).strip()

    shorts_hint_block = f"\n{get_yt_title_formulas_prompt_hint()}\n" if is_shorts else ""
    prompt = f"""
Anda adalah pakar konten dakwah & edukasi Islami untuk channel YouTube resmi **Islamic K1** (@islamick1832).
Sumber konten: "{clean_base}" (Durasi: {duration:.1f} detik, Mode Shorts: {is_shorts}).
Jika ada gambar terlampir, baca teks/pesan Islami di dalam gambar tersebut secara akurat.
{shorts_hint_block}
TUGAS ANDA:
Susun JSON murni berisi:
1. `title`: Judul YouTube Islami yang menarik (maks 85 karakter{', akhiri dengan #Shorts' if is_shorts else ''}).
2. `description_paragraphs`: Array berisi tepat 3 paragraf (gaya bahasa alami manusia, tanpa klise AI):
   - Paragraf 1 WAJIB diawali "Assalamu'alaikum Warahmatullahi Wabarakatuh." dan langsung memperkenalkan inti materi & kata kunci utama untuk keluarga Muslim.
   - Paragraf 2 mengulas hikmah, pelajaran penting, atau kandungan materi secara mendalam.
   - Paragraf 3 berisi kesimpulan, doa kebaikan, ajakan Subscribe channel Islamic K1, dan WAJIB diakhiri "Wassalamu'alaikum Warahmatullahi Wabarakatuh."
3. `chapters`: Array minimal 3 titik waktu `[{{"time_seconds": 0, "title": "..."}}, ...]` yang proporsional dengan durasi {duration:.1f} detik.
4. `hashtags`: Array 6 hashtag relevan (wajib ada `"#IslamicK1"`{', `"#Shorts"`' if is_shorts else ''}).
5. `tags`: Array 12 kata kunci SEO YouTube relevan.
6. `playlist_name`: Nama playlist yang paling cocok (contoh: `"Kajian Keluarga Muslim"`, `"Kisah Teladan Islami"`, atau nama kelas PAI jika terkait pelajaran PAI).
7. `localizations`: Terjemahan `title` dan ringkasan deskripsi ke 9 bahasa (`"en"`, `"ar"`, `"ms"`, `"tr"`, `"ur"`, `"fr"`, `"de"`, `"es"`, `"ru"`).

Kembalikan HANYA JSON murni.
"""
    data = None
    try:
        from google import genai
        from google.genai import types
        from PIL import Image

        client = genai.Client(
            api_key=gemini_api_key,
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        )
        contents_list: List[Any] = [prompt]
        if image_path and os.path.exists(image_path):
            try:
                im_obj = Image.open(image_path).convert("RGB")
                im_obj.thumbnail((1024, 1024))
                contents_list.insert(0, im_obj)
            except Exception:
                pass

        for model_name in ["gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"]:
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents_list,
                    config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.3),
                )
                raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (resp.text or "").strip())
                parsed = json.loads(raw)
                if parsed.get("title"):
                    data = parsed
                    break
            except Exception:
                time.sleep(0.8)
    except Exception:
        pass

    if not data:
        data = build_fallback_metadata(clean_base, duration, [])

    title_final = str(data.get("title") or clean_base).strip()
    try:
        from book_cover_helper import format_uniform_youtube_title

        title_final = format_uniform_youtube_title(title_final, title_or_filename, is_shorts=is_shorts)
    except Exception:
        if is_shorts and "#shorts" not in title_final.lower():
            title_final = f"{title_final[:82]} #Shorts"
    if is_shorts and "#shorts" not in title_final.lower():
        title_final = f"{title_final[:88]} #Shorts"
    data["title"] = sanitize_and_check_youtube_title(title_final, is_ai_shorts=is_shorts)

    paragraphs = humanize_narrative_paragraphs(data.get("description_paragraphs", []), lang="id")
    if len(paragraphs) < 3:
        paragraphs = [
            f"Assalamu'alaikum Warahmatullahi Wabarakatuh.\nSelamat datang di channel resmi Islamic K1. Pada kesempatan penuh berkah ini, mari kita simak bersama pembahasan dan inspirasi Islami mengenai {clean_base}.",
            f"Materi tentang {clean_base} ini dirangkum khusus untuk membantu keluarga, pelajar, dan sahabat Muslim mendapatkan ilmu yang bermanfaat, memperkuat iman, serta mengamalkan adab-adab mulia dalam keseharian.",
            "Semoga ilmu ini menjadi amal jariyah dan penuntun kebaikan bagi kita semua. Jangan lupa klik tombol Subscribe, Like, dan bagikan video channel Islamic K1 ini. Wassalamu'alaikum Warahmatullahi Wabarakatuh.",
        ]
    if "assalamu" not in paragraphs[0].lower():
        paragraphs[0] = "Assalamu'alaikum Warahmatullahi Wabarakatuh.\n\n" + paragraphs[0]
    if "wassalamu" not in paragraphs[-1].lower():
        paragraphs[-1] = paragraphs[-1] + "\n\nWassalamu'alaikum Warahmatullahi Wabarakatuh."

    timeline_str = validate_youtube_timeline(data.get("chapters", []), duration)
    hashtags = data.get("hashtags", ["#IslamicK1", "#KeluargaMuslim", "#EdukasiIslami", "#BelajarMengaji"])
    if is_shorts and "#Shorts" not in hashtags:
        hashtags.insert(0, "#Shorts")
    hashtags_str = " ".join([h if str(h).startswith("#") else f"#{h}" for h in hashtags[:8]])

    matched_ww = get_matching_wordwall_quiz_url(data.get("title") or clean_base)
    promo_block = get_islamic_k1_promo_and_donation_block(
        topic_title=data.get("title") or clean_base,
        wordwall_url=matched_ww,
    )
    clean_topic_q = re.sub(r"\s*#shorts\b.*$", "", str(data.get("title") or clean_base), flags=re.IGNORECASE).strip()
    if matched_ww:
        call_to_comment_top = (
            f"💬 PERTANYAAN & TANTANGAN HARI INI: Apa pelajaran terpenting dari {clean_topic_q[:65]} yang sudah kamu amalkan? "
            f"Yuk tulis jawabanmu & skor Kuis Wordwall-mu di kolom komentar! 👇"
        )
    else:
        call_to_comment_top = (
            f"💬 PERTANYAAN & DISKUSI HARI INI: Apa pelajaran terpenting dari {clean_topic_q[:65]} yang sudah kamu amalkan? "
            f"Yuk tulis jawabanmu di kolom komentar! 👇"
        )
    timeline_section = (
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 TIMELINE / CHAPTER PEMBAHASAN:\n"
        f"{timeline_str}\n"
        if timeline_str
        else ""
    )
    full_description = sanitize_youtube_description(
        f"{call_to_comment_top}\n\n"
        f"{paragraphs[0]}\n\n"
        f"{paragraphs[1]}\n\n"
        f"{timeline_section}"
        f"{promo_block}\n\n"
        f"{paragraphs[-1]}\n\n"
        f"{hashtags_str}",
        max_len=4900,
    )
    data["full_description"] = full_description
    data["timeline_text"] = timeline_str
    data["tags"] = sanitize_and_trim_youtube_tags(
        data.get("tags", ["IslamicK1", "Keluarga Muslim", "Edukasi Islami", "Belajar Mengaji"])
    )

    locs = data.get("localizations") or {}
    target_langs = ["en", "ar", "ms", "tr", "ur", "fr", "de", "es", "ru"]
    missing_langs = [lg for lg in target_langs if lg not in locs or not locs[lg].get("title")]
    if missing_langs:
        try:
            from deep_translator import GoogleTranslator
            for lg in missing_langs:
                try:
                    tr_t = GoogleTranslator(source="id", target=lg).translate(data["title"])[:95]
                    tr_d = GoogleTranslator(source="id", target=lg).translate(full_description[:3200])[:4800]
                    locs[lg] = {"title": tr_t, "description": tr_d}
                except Exception:
                    pass
        except Exception:
            pass
    data["localizations"] = humanize_localizations_map(locs, is_ai_shorts=is_shorts)
    return data
