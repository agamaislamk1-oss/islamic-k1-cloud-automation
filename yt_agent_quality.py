"""
Modul Offline & Gratis 24/7 `yt_agent_quality.py` (Integrasi `yt-title`, `yt-seo`, `yt-human`, & `yt-retention`)
untuk Pipeline Otomatisasi Cloud Channel YouTube **Islamic K1** (@islamick1832).

100% Pure Python 3 (Rp 0, 0 kredit Antigravity, tanpa koneksi eksternal), berjalan identik
di lokal maupun di GitHub Actions Cloud Runner Ubuntu 24/7.

ATURAN TETAP ISLAMIC K1 YANG DIJAGA KETAT:
1. Video pelajaran reguler / kitab / tafsir (`is_ai_shorts=False`):
   - TIDAK PERNAH mengubah `MI / MTs / MA` menjadi `Madrasah ...`
   - TIDAK PERNAH mengubah `PAIBP` menjadi `PAI Kelas`
   - TIDAK mengubah kata-kata judul asli; HANYA menghapus karakter tersembunyi Unicode `Cf` &
     tanda `<` / `>` yang ditolak YouTube API, serta memastikan batas `<= 100` karakter.
2. Video Shorts AI (`is_ai_shorts=True`, seperti `07_Antrian_Shorts_3_Menit` & `05_Antrian_Gambar_Shorts`):
   - Memanfaatkan 30 formula judul terbukti dari `yt-title` (`titles.json` & `titlecheck.py`).
   - Merapikan tanda seru/tanya berulang (`?!` / `!!`), mencegah huruf kapital berteriak (`> 2` kata ALL-CAPS),
     serta memastikan `#Shorts` muat rapi `<= 100` karakter.
3. Penghalus bahasa `yt-human` (`humanizer.py` + pembersih klise AI Bahasa Indonesia):
   - Dijalankan HANYA pada paragraf narasi AI & terjemahan (`localizations`), TIDAK menyentuh
     garis pemisah `━━━`, link spesifik Wordwall `/resource/<id>/<slug>`, atau link Buku Mengaji Jilid 1-3.
4. Pemeriksa SEO YouTube `yt-seo` (`seocheck.py`):
   - Chapters WAJIB mulai `0:00` (`00:00`), minimal `3` chapter, berurutan naik, jarak antar-chapter `>= 10` detik,
     dan jarak chapter terakhir ke akhir video `>= 10` detik (untuk video `< 30` detik, chapter dikosongkan agar tidak invalid).
   - Tags dihitung persis dengan rumus karakter YouTube (`<= 480` dari batas maksimum `500` karakter, tanpa `<` atau `>`).
   - Deskripsi bebas dari `<` / `>`, bebas dari link profil umum `wordwall.net/teacher/35799213`, dan `<= 4900` karakter.
"""

import re
from typing import Any, Dict, List

from yt_agent_data import humanizer, seocheck, titlecheck


# Singkatan resmi yang BOLEH tetap huruf besar pada judul Shorts AI
_ALLOWED_UPPER_ACRONYMS = {
    "PAI", "PAIBP", "MI", "MTS", "MA", "K13", "SD", "SMP", "SMA", "SMK",
    "SWT", "SAW", "AS", "RA", "QS", "HR",
    "AI", "MCU", "DC", "DNA", "UFO", "NASA", "FBI", "CIA", "VIP", "LED",
    "USB", "RPG", "FPS", "CGI", "VFX", "TV", "PC", "HP", "VR", "AR",
    "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII",
}

# Karakter zero-width / format siluman AI yang aman dihapus di SEMUA bahasa (termasuk Arab & Urdu)
# Catatan: U+200C (ZWNJ), U+200D (ZWJ), U+200E/U+200F/U+061C TIDAK dihapus pada bahasa Arab/Urdu!
_UNIVERSAL_INVISIBLE_AI_CHARS = set("\u200b\ufeff\u2060\u00ad\u2061\u2062\u2063\u2064\ufff9\ufffa\ufffb")

# Klise pembuka & basa-basi AI Bahasa Indonesia yang dipangkas agar terdengar alami seperti manusia
_ID_AI_CUT_PHRASES = [
    r"di era modern yang serba cepat ini,\s*",
    r"di era digital yang terus berkembang ini,\s*",
    r"di era digital saat ini,\s*",
    r"di era modern ini,\s*",
    r"di tengah dinamika kehidupan modern,\s*",
    r"tanpa berlama-lama lagi,\s*",
    r"tanpa basa-basi lagi,\s*",
    r"penting untuk dicatat bahwa\s+",
    r"perlu digarisbawahi bahwa\s+",
    r"perlu diingat bahwa\s+",
    r"sebagaimana yang kita ketahui bersama,\s*",
]

# Kata terjemahan kaku AI Bahasa Indonesia -> padanan hangat & alami
_ID_AI_SWAPS = [
    (r"\bmari kita selami lebih dalam\b", "mari kita bahas lebih jelas"),
    (r"\bmenyelami lebih dalam\b", "membahas lebih jelas"),
    (r"\bbukan hanya sekadar\b", "bukan sekadar"),
    (r"\btidak hanya sekadar\b", "tidak sekadar"),
    (r"\bmenavigasi kehidupan\b", "menjalani kehidupan"),
    (r"\blanskap kehidupan\b", "kehidupan"),
]


def get_yt_title_formulas_prompt_hint() -> str:
    """
    Mengambil 30 formula judul terbukti dari `yt-title` (`titles.json`) dan menyusun
    panduan ringkas + temuan `yt-retention` YouTube Studio Islamic K1 untuk prompt AI Shorts.
    """
    try:
        all_formulas = titlecheck.formulas()
    except Exception:
        all_formulas = []

    picked_ids = {2, 5, 7, 13, 16, 19, 24, 26, 28, 30}
    sample_lines = []
    for item in all_formulas:
        if item.get("id") in picked_ids:
            sample_lines.append(f"   - Pola \"{item['pattern']}\" ({item['use']})")

    formulas_block = "\n".join(sample_lines) if sample_lines else (
        "   - Pola \"{A} vs {B}\" (Perbandingan dua hal kuat/populer)\n"
        "   - Pola \"Cara Kerja {X} Sebenarnya\" (Penjelasan mekanisme keren yang bikin penasaran)\n"
        "   - Pola \"Apa Jadinya Kalau {Peristiwa}?\" (Pertanyaan dengan hasil mengejutkan)\n"
        "   - Pola \"Rahasia di Balik {X}\" (Sisi tersembunyi yang jarang diketahui)"
    )

    return (
        "PANDUAN FORMULA JUDUL `yt-title` & RETENSI `yt-retention`:\n"
        f"{formulas_block}\n"
        "   - ATURAN LAYAR HP (`titlecheck`): HP memotong judul di sekitar 60 karakter! Taruh kata kunci & daya tarik utama di 55 karakter pertama.\n"
        "   - ATURAN YOUTUBE: Dilarang memakai karakter `<` atau `>`, jangan menulis lebih dari 2 kata HURUF KAPITAL penuh, dan jangan mengulang tanda baca seperti `?!` atau `!!` (cukup `?` atau `!`).\n"
        "   - INSIGHT RETENSI (`yt-retention`): Jangan pernah memulai kalimat pembuka dengan basa-basi lambat seperti 'Selamat datang di alur cerita...'; langsung masuk ke fakta/konflik inti sejak kalimat pertama!"
    )


def _replace_angle_brackets(text: str) -> str:
    """YouTube API menolak `<` dan `>` pada judul, deskripsi, dan tags (HTTP 400)."""
    if not text:
        return ""
    return text.replace("<", "(").replace(">", ")")


def sanitize_and_check_youtube_title(title: str, is_ai_shorts: bool = False) -> str:
    """
    Memeriksa & membersihkan judul YouTube sesuai `yt-title` (`titlecheck.py`):
    - Jika `is_ai_shorts=False` (video pelajaran reguler MI/MTs/MA, PAIBP, Kitab, Tafsir):
      100% MEMPERTAHANKAN kata-kata, singkatan `MI/MTs/MA`, `PAIBP`, dan pemisah `I`!
      Hanya menghapus karakter format tersembunyi `Cf`, mengganti `<`/`>` yang dilarang YouTube,
      merapikan spasi ujung, dan membatasi `<= 100` karakter.
    - Jika `is_ai_shorts=True` (video Shorts buatan AI di folder 07 / 05):
      Juga merapikan tanda baca ganda (`?!` -> `?`, `!!` -> `!`), menenangkan kata ALL-CAPS berlebih
      (> 2 kata kapital yang bukan singkatan resmi), dan memastikan `#Shorts` muat `<= 100` karakter.
    """
    if not title:
        return "Kajian & Edukasi Keluarga Muslim - Islamic K1"

    # 1. Bersihkan karakter format tersembunyi (Cf) & spasi ganjil
    drop = set(humanizer.hidden_chars(title))
    chars = []
    for i, ch in enumerate(title):
        if i in drop or ch in _UNIVERSAL_INVISIBLE_AI_CHARS:
            continue
        if ch in humanizer.ODD_SPACES or ch in humanizer.LINE_BREAKS:
            chars.append(" ")
        else:
            chars.append(ch)
    cleaned = "".join(chars)
    cleaned = _replace_angle_brackets(cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()

    if not is_ai_shorts:
        # JANGAN UBAH ISI JUDUL REGULER (MI/MTs/MA, PAIBP, Kitab, dll. 100% utuh!)
        if len(cleaned) > titlecheck.LIMIT:
            cleaned = cleaned[: titlecheck.LIMIT].rstrip()
        return cleaned

    # 2. Mode AI Shorts (`is_ai_shorts=True`): pisahkan `#Shorts` sementara
    has_shorts_tag = bool(re.search(r"#shorts\b", cleaned, flags=re.IGNORECASE))
    core = re.sub(r"\s*#shorts\b.*$", "", cleaned, flags=re.IGNORECASE).strip()

    # Luruskan kutip lengkung & elipsis
    core = re.sub("[" + humanizer.CURLY_SINGLE + "]", "'", core)
    core = re.sub("[" + humanizer.CURLY_DOUBLE + "]", '"', core)
    core = core.replace(humanizer.ELLIPSIS, "...")

    # Normalisasi `?!`, `!?`, `!!`, `??` agar lolos `titlecheck` (`repeated ! or ?`)
    core = re.sub(r"[!?]{2,}", lambda m: "?" if "?" in m.group(0) else "!", core)

    # Cek kata ALL-CAPS berlebih (> 2 kata kapital panjang > 2 huruf terasa berteriak menurut `titlecheck`)
    caps_words = [w for w in re.findall(r"[A-Za-z']+", core) if len(w) > 2 and w.isupper()]
    if len(caps_words) > 2:
        def _calm_word(match: re.Match) -> str:
            w = match.group(0)
            if len(w) <= 2 or not w.isupper():
                return w
            if w.upper() in _ALLOWED_UPPER_ACRONYMS:
                return w
            return w.capitalize()

        core = re.sub(r"[A-Za-z']+", _calm_word, core)

    max_core = 92 if has_shorts_tag else titlecheck.LIMIT
    if len(core) > max_core:
        trimmed = core[:max_core]
        if " " in trimmed[max_core - 18 :]:
            trimmed = trimmed.rsplit(" ", 1)[0]
        core = trimmed.rstrip(" ,;:-(")

    final_title = f"{core} #Shorts".strip() if has_shorts_tag else core
    if len(final_title) > titlecheck.LIMIT:
        final_title = final_title[: titlecheck.LIMIT].rstrip()

    # Jalankan pemeriksaan resmi `titlecheck.check()`
    ok, _ = titlecheck.check(final_title)
    if not ok:
        final_title = _replace_angle_brackets(final_title)[: titlecheck.LIMIT].strip()
    return final_title


def _capitalize_sentences(text: str) -> str:
    if not text:
        return text
    text = text[0].upper() + text[1:]
    return re.sub(
        r"([.!?]\s+)([a-z])",
        lambda m: m.group(1) + m.group(2).upper(),
        text,
    )


def humanize_text_by_lang(text: str, lang: str = "id") -> str:
    """
    Membersihkan jejak AI (`yt-human`) pada teks narasi sesuai bahasa:
    - Bahasa Inggris (`en`): menjalankan langsung `humanizer.clean()` (`words.json` swap + cut + unicode).
    - Bahasa Indonesia (`id`): menghapus karakter format tersembunyi `Cf`, kutip lengkung, em-dash `—` di tengah kalimat,
      karakter `<` / `>`, serta memangkas klise basa-basi AI Bahasa Indonesia TANPA menyentuh salam Islami.
    - Bahasa lainnya (`ar`, `ms`, `tr`, `ur`, `fr`, `de`, `es`, `ru`): menghapus zero-width siluman & `<`/`>`
      tanpa merusak ZWNJ/RTL bahasa Arab & Urdu.
    """
    if not text or not text.strip():
        return ""

    lang_low = (lang or "id").lower()

    if lang_low == "en":
        cleaned_en, _ = humanizer.clean(text)
        return _replace_angle_brackets(cleaned_en.strip())

    if lang_low in ("ar", "ur"):
        out = "".join(
            " " if (ch in humanizer.ODD_SPACES or ch in humanizer.LINE_BREAKS) else ch
            for ch in text
            if ch not in _UNIVERSAL_INVISIBLE_AI_CHARS
        )
        out = _replace_angle_brackets(out)
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r"\n{3,}", "\n\n", out)
        return out.strip()

    # Bahasa Indonesia (`id`) & bahasa Latin/Cyrillic lainnya (`ms`, `tr`, `fr`, `de`, `es`, `ru`)
    drop = set(humanizer.hidden_chars(text))
    chars = []
    for i, ch in enumerate(text):
        if i in drop or ch in _UNIVERSAL_INVISIBLE_AI_CHARS:
            continue
        if ch in humanizer.ODD_SPACES:
            chars.append(" ")
        elif ch in humanizer.LINE_BREAKS:
            chars.append("\n")
        else:
            chars.append(ch)
    out = "".join(chars)
    out = _replace_angle_brackets(out)
    out = re.sub("[" + humanizer.CURLY_SINGLE + "]", "'", out)
    out = re.sub("[" + humanizer.CURLY_DOUBLE + "]", '"', out)
    out = out.replace(humanizer.ELLIPSIS, "...")
    # Ubah em-dash AI (` — `) di tengah kalimat menjadi koma (TIDAK menyentuh garis `━` U+2501!)
    out = re.sub(r"[ \t]*" + humanizer.EM + r"[ \t]*", ", ", out)

    if lang_low == "id":
        masked, urls = humanizer.mask_urls(out)
        for cut_rx in _ID_AI_CUT_PHRASES:
            masked = re.sub(cut_rx, "", masked, flags=re.IGNORECASE)
        for src_rx, rep_str in _ID_AI_SWAPS:
            masked = re.sub(src_rx, rep_str, masked, flags=re.IGNORECASE)
        out = humanizer.unmask(masked, urls)
        out = re.sub(r"[ \t]+([,.;:!?])", r"\1", out)
        out = re.sub(r",[ \t]*([,.;:!?])", r"\1", out)
        out = "\n".join(_capitalize_sentences(line.strip()) if line.strip() else "" for line in out.split("\n"))

    out = re.sub(r"(?<=\S)[ \t]{2,}", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def humanize_narrative_paragraphs(paragraphs: List[str], lang: str = "id") -> List[str]:
    """Menjalankan `humanize_text_by_lang` pada setiap paragraf narasi AI."""
    cleaned_list: List[str] = []
    for p in paragraphs or []:
        cp = humanize_text_by_lang(str(p), lang=lang)
        if cp:
            cleaned_list.append(cp)
    return cleaned_list


def humanize_localizations_map(locs: Dict[str, Dict[str, str]], is_ai_shorts: bool = False) -> Dict[str, Dict[str, str]]:
    """
    Membersihkan seluruh 9–10 bahasa di `localizations` dengan `yt-human` & `yt-title`/`yt-seo`
    agar tidak pernah ditolak YouTube API karena `<` / `>` atau karakter siluman.
    """
    if not isinstance(locs, dict):
        return {}
    out: Dict[str, Dict[str, str]] = {}
    for lg, val in locs.items():
        if not isinstance(val, dict):
            continue
        raw_t = str(val.get("title") or "").strip()
        raw_d = str(val.get("description") or "").strip()
        if not raw_t and not raw_d:
            continue
        if lg == "id":
            clean_t = sanitize_and_check_youtube_title(raw_t, is_ai_shorts=is_ai_shorts)
            clean_d = sanitize_youtube_description(raw_d, max_len=4900)
        else:
            clean_t = humanize_text_by_lang(raw_t, lang=lg)
            clean_t = _replace_angle_brackets(clean_t).replace("\n", " ").strip()[: titlecheck.LIMIT]
            clean_d = sanitize_youtube_description(humanize_text_by_lang(raw_d, lang=lg), max_len=4900)
        if clean_t:
            out[lg] = {"title": clean_t, "description": clean_d}
    return out


def validate_and_fix_seo_chapters(chapters: List[Dict[str, Any]], total_duration: float) -> str:
    """
    Memastikan format Timeline/Chapters 100% lulus pemeriksaan `seocheck.chapters()`:
    1. Jika `int(total_duration) < 30` detik (misal Shorts 20 detik), kembalikan `""` karena
       YouTube mewajibkan minimal 3 chapter @ >= 10 detik (3 x 10s = 30 detik).
    2. Chapter pertama WAJIB `00:00` (`0:00`).
    3. Minimal `3` chapter, berurutan naik, selisih antar-chapter `>= 10` detik (`seocheck.CHAPTER_MIN`).
    4. Chapter terakhir minimal `10` detik sebelum video berakhir (`int(total_duration) - last >= 10`).
    """
    dur_int = int(float(total_duration or 0))
    if dur_int < 3 * seocheck.CHAPTER_MIN:
        return ""

    valid_chapters = []
    last_sec = -seocheck.CHAPTER_MIN - 5

    for ch in chapters or []:
        if not isinstance(ch, dict):
            continue
        try:
            sec = int(float(ch.get("time_seconds", 0)))
        except Exception:
            sec = 0
        raw_title = str(ch.get("title", "Pembahasan Utama")).strip()
        # Bersihkan timestamp ganda di depan judul chapter & karakter `<`/`>`
        raw_title = re.sub(r"^\s*\(?(?:\d{1,2}:)?\d{1,2}:\d{2}\)?\s*[-–—:|.)]?\s*", "", raw_title).strip()
        raw_title = _replace_angle_brackets(raw_title) or "Pembahasan Utama"

        if not valid_chapters:
            sec = 0
        if sec < 0 or sec > dur_int - seocheck.CHAPTER_MIN:
            continue
        if sec - last_sec >= seocheck.CHAPTER_MIN:
            valid_chapters.append((sec, raw_title))
            last_sec = sec

    if len(valid_chapters) < 3:
        c1 = max(seocheck.CHAPTER_MIN, min(int(dur_int * 0.35), dur_int - 2 * seocheck.CHAPTER_MIN))
        c2 = max(c1 + seocheck.CHAPTER_MIN, min(int(dur_int * 0.70), dur_int - seocheck.CHAPTER_MIN))
        valid_chapters = [
            (0, "Pembukaan & Pengantar Materi"),
            (c1, "Pembahasan Inti & Hikmah Utama"),
            (c2, "Kesimpulan & Penutup"),
        ]

    lines = []
    for sec, ch_title in valid_chapters:
        hours = sec // 3600
        minutes = (sec % 3600) // 60
        secs = sec % 60
        if dur_int >= 3600 or hours > 0:
            ts = f"{hours:02d}:{minutes:02d}:{secs:02d}"
        else:
            ts = f"{minutes:02d}:{secs:02d}"
        lines.append(f"{ts} {ch_title}")

    result_text = "\n".join(lines)
    _, problems = seocheck.chapters(result_text, length=dur_int)
    if problems:
        # Fallback matematis yang dijamin 100% bebas error seocheck
        c1 = seocheck.CHAPTER_MIN
        c2 = max(2 * seocheck.CHAPTER_MIN, dur_int - seocheck.CHAPTER_MIN)
        result_text = (
            f"00:00 Pembukaan & Pengantar Materi\n"
            f"{c1 // 60:02d}:{c1 % 60:02d} Pembahasan Inti & Hikmah Utama\n"
            f"{c2 // 60:02d}:{c2 % 60:02d} Kesimpulan & Penutup"
        )
    return result_text


def sanitize_and_trim_youtube_tags(tags: List[str], max_chars: int = 480) -> List[str]:
    """
    Memastikan daftar `tags` YouTube 100% mematuhi aturan `seocheck.py` (`TAGS_MAX = 500`):
    - Menghapus tanda `#`, `<`, `>`, dan karakter format tersembunyi.
    - Menghapus duplikat (case-insensitive) sambil mempertahankan urutan tag terkuat di depan.
    - Menghitung total karakter persis seperti YouTube API (tag berspasi dihitung +2 tanda kutip + koma pemisah)
      dan memangkas tag paling belakang hingga `<= max_chars` (default 480, aman di bawah 500).
    """
    limit = min(max_chars, seocheck.TAGS_MAX)
    cleaned: List[str] = []
    seen = set()

    for raw in tags or []:
        t = str(raw or "").strip().lstrip("#").strip()
        t = "".join(ch for ch in t if ch not in _UNIVERSAL_INVISIBLE_AI_CHARS)
        t = t.replace("<", "").replace(">", "").replace('"', "").replace(",", " ")
        t = re.sub(r"\s+", " ", t).strip()
        if len(t) < 2 or len(t) > 90:
            continue
        key = t.lower()
        if key in seen:
            continue
        candidate = cleaned + [t]
        if seocheck.tag_char_total(candidate) <= limit:
            cleaned.append(t)
            seen.add(key)

    if not cleaned:
        cleaned = ["Islamic K1", "Keluarga Muslim", "Pendidikan Agama Islam"]
    return cleaned


def parse_iso8601_duration_seconds(iso_dur: str) -> float:
    """Mengubah durasi ISO-8601 YouTube (misal `PT1H22M15S`, `PT4M5S`, `PT45S`) menjadi total detik akurat."""
    if not iso_dur:
        return 180.0
    m_hr = re.search(r"(\d+)H", iso_dur)
    m_min = re.search(r"(\d+)M", iso_dur)
    m_sec = re.search(r"(\d+)S", iso_dur)
    total = (
        (int(m_hr.group(1)) * 3600 if m_hr else 0)
        + (int(m_min.group(1)) * 60 if m_min else 0)
        + (int(m_sec.group(1)) if m_sec else 0)
    )
    return float(total) if total > 0 else 180.0


_STRUCTURED_LINE_PREFIXES = (
    "━", "📌", "🎮", "👉", "📝", "1.", "2.", "3.",
    "📖", "📗", "📘", "📙", "🤝", "Silahkan klik",
    "Tim Islamic K1", "Instagram :", "YouTube :",
    "Islamic Studies - Buku Catatan", "Bantu anak & santri",
    "[Ref:", "#", "💬",
)


def polish_existing_youtube_description(
    live_desc: str,
    live_title: str,
    duration_sec: float,
    specific_wordwall_url: str = "",
    is_general_short: bool = False,
) -> str:
    """
    Memoles otomatis deskripsi video yang SUDAH TAYANG / SUDAH TERJADWAL di YouTube (`Step 6B`):
    1. Menghapus kalimat lama yang menjanjikan hadiah/apresiasi spesial (jika masih ada di video lama).
    2. Mengganti/menghapus link umum `wordwall.net/teacher/35799213`, DAN menyisipkan otomatis blok
       Kuis Wordwall spesifik (`/resource/<id>/<slug>`) pada video pelajaran/kajian lama yang kuisnya baru tersedia!
       (TIDAK menyentuh video Shorts hiburan/mainan `is_general_short=True`).
    3. Memeriksa & memperbaiki otomatis blok Timeline/Chapters dengan `seocheck.chapters()` (misal chapter terakhir
       `< 10` detik dari akhir video atau jarak `< 10` detik yang membuat chapter bar YouTube gagal muncul).
    4. Menghaluskan paragraf narasi dengan `yt-human` TANPA merusak garis `━━━`, link Buku Mengaji, salam, atau `[Ref:...]`.
    """
    if not live_desc or not live_desc.strip():
        return ""

    desc = live_desc

    # 1. Hapus janji hadiah/apresiasi lama jika ada pada video lama sebelum aturan 1 Des 2026
    desc = re.sub(
        r"[ \t]*Komentar dan skor terbaik akan mendapatkan apresiasi spesial dari Tim Islamic K1!?\s*",
        " ",
        desc,
        flags=re.IGNORECASE,
    )

    # 2. Bersihkan link Wordwall generik teacher/35799213
    if "wordwall.net/teacher/35799213" in desc.lower():
        if (not is_general_short) and specific_wordwall_url and "/resource/" in specific_wordwall_url:
            desc = re.sub(
                r"https?://wordwall\.net/teacher/35799213/?",
                specific_wordwall_url,
                desc,
                flags=re.IGNORECASE,
            )
        else:
            desc = re.sub(
                r"(?:━+\s*\n)?🎮\s*UJI PEMAHAMANMU[\s\S]*?wordwall\.net/teacher/35799213[\s\S]*?(?=\n━+\s*\n📖|\n📖|\n━+\s*\n🤝|\n\n|$)",
                "",
                desc,
                flags=re.IGNORECASE,
            )
            desc = re.sub(r"^.*wordwall\.net/teacher/35799213.*$\n?", "", desc, flags=re.IGNORECASE | re.MULTILINE)
            desc = re.sub(r"\s*&\s*skor\s+Kuis\s+Wordwall-mu", "", desc, flags=re.IGNORECASE)

    # 3. Sisipkan kuis spesifik Wordwall baru jika video reguler belum punya link `/resource/` tetapi kuisnya sekarang sudah ada!
    if (
        not is_general_short
        and specific_wordwall_url
        and "/resource/" in specific_wordwall_url
        and "wordwall.net/resource/" not in desc.lower()
        and "📖 MILIKI BUKU CATATAN" in desc
    ):
        clean_t = re.sub(r"\s*#shorts\b.*$", "", (live_title or "materi video ini"), flags=re.IGNORECASE).strip()
        ww_insert = (
            "🎮 UJI PEMAHAMANMU — MAINKAN GAME KUIS INTERAKTIF (WORDWALL 25 SOAL):\n"
            f"Sudah menyimak pembahasan {clean_t[:70]} sampai selesai? Yuk uji pemahamanmu lewat Gameshow Quiz (25 Soal Pilihan Ganda) di bawah ini:\n"
            f"👉 Klik untuk Main Kuis Wordwall: {specific_wordwall_url}\n"
            "📝 Yuk berlatih bersama:\n"
            "1. Mainkan kuisnya sampai selesai untuk menguji pemahaman materi ini!\n"
            "2. Bagikan skor hasil latihanmu atau hikmah yang kamu pelajari di kolom komentar agar kita bisa belajar bersama!\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )
        desc = desc.replace("📖 MILIKI BUKU CATATAN", ww_insert + "📖 MILIKI BUKU CATATAN", 1)

    # 3B. Pastikan link utama Website Game Edukasi Islamic K1 (https://bkab-game-edukasi.pages.dev/)
    #     beserta akses paket https://lynk.id/islamick1 terpasang di SELURUH video
    game_web_url = "https://bkab-game-edukasi.pages.dev/"
    lynk_url = "https://lynk.id/islamick1"
    if "bkab-game-edukasi.pages.dev" not in desc.lower():
        if is_general_short:
            short_block = (
                f"\n\n🕹️ Yuk coba Game Edukasi Islamic K1!\n"
                f"🌐 Mainkan langsung: {game_web_url}\n"
                f"🛒 Info & akses lengkap: {lynk_url}\n"
            )
            if "🌐 Website Game Edukasi Islamic K1:" in desc:
                desc = re.sub(
                    r"\n*🌐\s*Website Game Edukasi Islamic K1:.*lynk\.id/islamick1.*\n?",
                    short_block,
                    desc,
                    flags=re.IGNORECASE,
                )
            else:
                ht_match = re.search(r"(\n\s*#[A-Za-z0-9_]+)", desc)
                if ht_match:
                    desc = desc[: ht_match.start()] + short_block + desc[ht_match.start() :]
                else:
                    desc = desc.rstrip() + short_block
        else:
            game_block = (
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "🕹️ COBA GAME EDUKASI ISLAMIC K1:\n"
                "Yuk uji pemahaman & belajar sambil bermain di Website Game Edukasi Islamic K1!\n"
                f"🌐 Mainkan langsung: {game_web_url}\n"
                f"🛒 Info & akses paket lengkap: {lynk_url}\n"
            )
            if "🌐 WEBSITE GAME EDUKASI ISLAMIC K1:" in desc:
                desc = re.sub(
                    r"(?:━+\s*\n)?🌐\s*WEBSITE GAME EDUKASI ISLAMIC K1:\s*\n.*lynk\.id/islamick1.*\n?",
                    game_block,
                    desc,
                    flags=re.IGNORECASE,
                )
            elif "📖 MILIKI BUKU CATATAN" in desc:
                desc = desc.replace("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n📖 MILIKI BUKU CATATAN", game_block + "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n📖 MILIKI BUKU CATATAN", 1)
                if "bkab-game-edukasi.pages.dev" not in desc.lower():
                    desc = desc.replace("📖 MILIKI BUKU CATATAN", game_block + "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n📖 MILIKI BUKU CATATAN", 1)
            elif "🤝 DUKUNG DAKWAH" in desc:
                desc = desc.replace("🤝 DUKUNG DAKWAH", game_block + "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n🤝 DUKUNG DAKWAH", 1)
            else:
                ht_match = re.search(r"(\n\s*#[A-Za-z0-9_]+)", desc)
                if ht_match:
                    desc = desc[: ht_match.start()] + "\n" + game_block + desc[ht_match.start() :]
                else:
                    desc = desc.rstrip() + "\n\n" + game_block

    # 4. Periksa & perbaiki otomatis blok Chapters dengan `seocheck.chapters()` jika bermasalah
    dur_int = int(float(duration_sec or 180.0))
    found_ch, probs_ch = seocheck.chapters(desc, length=dur_int)
    if found_ch and probs_ch:
        fixed_tl = validate_and_fix_seo_chapters(
            [{"time_seconds": sec, "title": name} for sec, name in found_ch],
            float(dur_int),
        )
        out_lines = []
        replaced_block = False
        i_ln = 0
        raw_lines = desc.splitlines()
        while i_ln < len(raw_lines):
            ln = raw_lines[i_ln]
            if seocheck.STAMP.match(ln):
                if not replaced_block:
                    if fixed_tl:
                        out_lines.extend(fixed_tl.splitlines())
                    elif out_lines and "📌 TIMELINE" in out_lines[-1]:
                        out_lines.pop()
                        if out_lines and out_lines[-1].strip().startswith("━"):
                            out_lines.pop()
                    replaced_block = True
                i_ln += 1
                continue
            out_lines.append(ln)
            i_ln += 1
        desc = "\n".join(out_lines)

    # 5. Haluskan baris paragraf narasi dengan `yt-human` tanpa menyentuh baris terstruktur/link/divider
    polished_lines = []
    for ln in desc.splitlines():
        stripped = ln.strip()
        if not stripped:
            polished_lines.append("")
            continue
        if (
            stripped.startswith(_STRUCTURED_LINE_PREFIXES)
            or seocheck.STAMP.match(stripped)
            or "https://" in stripped
            or "http://" in stripped
        ):
            clean_struct = "".join(ch for ch in ln if ch not in _UNIVERSAL_INVISIBLE_AI_CHARS)
            polished_lines.append(_replace_angle_brackets(clean_struct))
        else:
            polished_lines.append(humanize_text_by_lang(stripped, lang="id"))

    return sanitize_youtube_description("\n".join(polished_lines), max_len=4900)


def sanitize_youtube_description(desc: str, max_len: int = 4900) -> str:
    """
    Memeriksa & mengamankan deskripsi YouTube sesuai `yt-seo` (`seocheck.py`) & aturan Islamic K1:
    - Mengganti `<` dan `>` (ditolak keras oleh YouTube API pada deskripsi!).
    - Menghapus karakter zero-width siluman tanpa menyentuh garis `━━━`, emoji `📗📘📙🎮`, atau URL.
    - Memastikan TIDAK ADA link profil umum `wordwall.net/teacher/35799213`.
    - Membatasi jumlah hashtag maksimal 15 (agar tidak dianggap spam oleh YouTube).
    - Memotong dengan aman pada batas baris/spasi `<= max_len` (di bawah `DESC_MAX = 5000`) tanpa memutus URL.
    """
    if not desc:
        return ""

    out = "".join(ch for ch in desc if ch not in _UNIVERSAL_INVISIBLE_AI_CHARS)
    out = _replace_angle_brackets(out)

    # Safety net: jangan pernah biarkan link umum teacher/35799213 lolos
    if "wordwall.net/teacher/35799213" in out.lower():
        out = re.sub(r"^.*wordwall\.net/teacher/35799213.*$\n?", "", out, flags=re.IGNORECASE | re.MULTILINE)
        out = re.sub(r"https?://wordwall\.net/teacher/35799213/?", "", out, flags=re.IGNORECASE)

    # Batasi hashtag maksimal 15 sesuai `seocheck.py`
    hashtag_count = 0

    def _cap_hashtag(match: re.Match) -> str:
        nonlocal hashtag_count
        hashtag_count += 1
        return match.group(0) if hashtag_count <= 15 else ""

    out = re.sub(r"(?<![\w#])#\w+", _cap_hashtag, out)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()

    hard_cap = min(max_len, seocheck.DESC_MAX - 50)
    if len(out) > hard_cap:
        cut = out[:hard_cap]
        # Jangan memotong di tengah baris/URL
        if "\n" in cut[hard_cap - 250 :]:
            cut = cut.rsplit("\n", 1)[0]
        elif " " in cut[hard_cap - 120 :]:
            cut = cut.rsplit(" ", 1)[0]
        out = cut.rstrip()

    return out
