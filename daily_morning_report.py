"""
Laporan Pagi Harian Otomatis (06:00 WIB -> ary.fahra@gmail.com)
Channel YouTube: Islamic K1 (https://www.youtube.com/@islamick1832)

100% GRATIS (Rp 0), berjalan otomatis 24/7 di GitHub Actions Cloud (0 kredit Antigravity)
tanpa komputer menyala.

Fitur:
1. Ringkasan 24 jam terakhir dari Google Drive (`upload_history_islamick1.json`):
   - Video yang diupload/diproses dalam 24 jam terakhir
   - Total video terjadwal, status jadwal Opsi A (05:00, 06:30, 12:00, 15:30, 19:00, 20:30 WIB) hari ini & besok
   - Slot kosong yang terdeteksi di 7 hari ke depan
   - Progres audit SEO/Chapters/Humanizer (`Step 6B`), pembersihan Wordwall generik (`Step 5E`), & moderasi komentar
2. Statistik live channel YouTube (Subscriber, Total Views, Total Video).
3. Status antrian Google Drive (01_NotebookLM, 05_GambarShorts, 06_GambarAudio, 07_Shorts3Menit, & folder output NotebookLM).
4. Status progres Wordwall (`wordwall_links_map.json` & sisa `wordwall_quiz_queue.json`).
5. Saran & masukan strategis berbasis skill `youtube-agent` (`yt-retention`, `yt-title`, `yt-seo`, `yt-plan`, `yt-human`).
6. Daftar tugas menunggu persetujuan/login browser (Wordwall, Batch Thumbnail Disney/Comic, cek ID `zAVCgLmCY_I`).
"""

import argparse
import json
import os
import re
import smtplib
import ssl
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Tuple

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

TZ_WIB = timezone(timedelta(hours=7))
TZ_UTC = timezone.utc

DEFAULT_RECIPIENT = "ary.fahra@gmail.com"
NOTEBOOKLM_OUTPUT_FOLDER_ID = "1b7uPI-5Wp6gTgMnKfsixVBR7rRIZsZA9"
OPSI_A_SLOTS = [(5, 0), (6, 30), (12, 0), (15, 30), (19, 0), (20, 30)]


def _safe_iso_to_wib(iso_str: str):
    if not iso_str:
        return None
    try:
        return datetime.fromisoformat(str(iso_str).replace("Z", "+00:00")).astimezone(TZ_WIB)
    except Exception:
        return None


def _load_wordwall_stats() -> Dict[str, Any]:
    map_p = os.path.join(BASE_DIR, "wordwall_links_map.json")
    q_p = os.path.join(BASE_DIR, "wordwall_quiz_queue.json")
    total_mapped = 0
    fikih_count = 0
    pending_q = 0
    next_items: List[str] = []

    if os.path.exists(map_p):
        try:
            with open(map_p, encoding="utf-8") as f:
                wm = json.load(f)
            total_mapped = len(wm.get("items", []))
            fikih_count = len(wm.get("fikih_kelas_bab", {}))
        except Exception:
            pass

    if os.path.exists(q_p):
        try:
            with open(q_p, encoding="utf-8") as f:
                wq = json.load(f)
            items = wq if isinstance(wq, list) else wq.get("items") or wq.get("queue") or []
            pending_list = [x for x in items if not (isinstance(x, dict) and x.get("done"))]
            pending_q = len(pending_list)
            for it in pending_list[:3]:
                if isinstance(it, dict):
                    next_items.append(str(it.get("title") or it.get("name") or it.get("topic") or "Kuis Wordwall"))
                else:
                    next_items.append(str(it))
        except Exception:
            pass

    return {
        "total_mapped": total_mapped,
        "fikih_mapped": fikih_count,
        "pending_queue": pending_q,
        "next_items": next_items,
    }


def _audit_duplicates_and_policy_risks(hist: Dict[str, Any]) -> Dict[str, Any]:
    """
    Mendeteksi otomatis setiap pagi:
    1. Video duplikat / dibuat berulang (judul kembar persis atau Kitab + Bagian kembar).
    2. Potensi pelanggaran kebijakan / batas YouTube:
       - Judul > 100 karakter atau mengandung `<` / `>`
       - Deskripsi > 5000 karakter atau mengandung `<` / `>`
       - Lebih dari 15 hashtag (dianggap spam oleh YouTube)
       - Masih ada link Wordwall profil umum `wordwall.net/teacher/35799213`
       - Masih ada kalimat janji hadiah/apresiasi spesial
    """
    cached = hist.get("cached_youtube_videos", [])
    by_norm: Dict[str, List[Tuple[str, str]]] = {}
    policy_risks: List[Dict[str, str]] = []
    seen = set()

    for v in cached:
        vid = str(v.get("video_id") or "").strip()
        title = str(v.get("title") or "").strip()
        desc = str(v.get("description") or "")
        if not vid or vid in seen:
            continue
        seen.add(vid)

        if title:
            nt = re.sub(r"[^a-z0-9]+", "", title.lower())
            if len(nt) >= 12:
                by_norm.setdefault(nt, []).append((vid, title))

        issues = []
        if len(title) > 100:
            issues.append(f"Judul {len(title)} char (>100)")
        if "<" in title or ">" in title:
            issues.append("Judul mengandung < atau >")
        if len(desc) > 5000:
            issues.append(f"Deskripsi {len(desc)} char (>5000)")
        if "<" in desc or ">" in desc:
            issues.append("Deskripsi mengandung < atau >")
        if len(re.findall(r"(?<![\w#])#\w+", desc)) > 15:
            issues.append("Hashtag > 15 (risiko spam)")
        if "wordwall.net/teacher/35799213" in desc.lower():
            issues.append("Link Wordwall generik masih ada")
        if "apresiasi spesial" in desc.lower():
            issues.append("Kalimat janji apresiasi lama masih ada")

        if issues:
            policy_risks.append({
                "id": vid,
                "title": title[:65],
                "issues": ", ".join(issues),
            })

    dup_groups = []
    for nt, vs in by_norm.items():
        uniq = list({x[0]: x for x in vs}.values())
        if len(uniq) > 1:
            dup_groups.append({
                "title": uniq[0][1][:70],
                "count": len(uniq),
                "ids": [x[0] for x in uniq],
            })
    dup_groups.sort(key=lambda x: -x["count"])

    return {
        "dup_groups_count": len(dup_groups),
        "dup_extra_total": sum(g["count"] - 1 for g in dup_groups),
        "dup_groups": dup_groups[:20],
        "policy_risks_count": len(policy_risks),
        "policy_risks": policy_risks[:15],
    }


def _collect_channel_and_drive_data() -> Dict[str, Any]:
    from pipeline import (
        DRIVE_IMAGE_AUDIO_FOLDER,
        DRIVE_IMAGE_SHORTS_FOLDER,
        DRIVE_QUEUE_FOLDER,
        DRIVE_ROOT_FOLDER,
        DRIVE_SHORTS_3MIN_FOLDER,
        ensure_drive_folder,
        get_google_services,
        load_upload_history,
    )

    now_wib = datetime.now(TZ_WIB)
    cutoff_24h = now_wib - timedelta(hours=24)

    youtube, drive = get_google_services()
    root_id = ensure_drive_folder(drive, DRIVE_ROOT_FOLDER)
    hist, _ = load_upload_history(drive, root_id)

    # 1. Channel stats
    ch_stats = {"title": "Islamic K1", "subs": "N/A", "views": "N/A", "videos": "N/A"}
    try:
        ch_res = youtube.channels().list(part="snippet,statistics", mine=True).execute(num_retries=2)
        if ch_res.get("items"):
            it = ch_res["items"][0]
            st = it.get("statistics", {})
            ch_stats = {
                "title": it.get("snippet", {}).get("title", "Islamic K1"),
                "subs": f"{int(st.get('subscriberCount', 0)):,}".replace(",", "."),
                "views": f"{int(st.get('viewCount', 0)):,}".replace(",", "."),
                "videos": f"{int(st.get('videoCount', 0)):,}".replace(",", "."),
            }
    except Exception as e:
        ch_stats["error"] = str(e)[:100]

    # 2. Uploaded in last 24h & future schedule map
    uploaded_map = hist.get("uploaded_files", {})
    recent_24h: List[Dict[str, str]] = []
    slot_map: Dict[str, List[str]] = {}
    future_count = 0

    for fid, info in uploaded_map.items():
        if not isinstance(info, dict):
            continue
        proc_dt = _safe_iso_to_wib(info.get("processed_at", ""))
        title = str(info.get("youtube_title") or info.get("original_name") or "Video")
        sched_dt = _safe_iso_to_wib(info.get("scheduled_publish_at", ""))
        vid_id = str(info.get("youtube_video_id") or "")

        if proc_dt and proc_dt >= cutoff_24h:
            recent_24h.append({
                "id": vid_id,
                "title": title,
                "processed": proc_dt.strftime("%d/%m %H:%M WIB"),
                "scheduled": sched_dt.strftime("%d/%m/%Y %H:%M WIB") if sched_dt else "Draft / Manual",
            })

        if sched_dt and sched_dt > now_wib:
            future_count += 1
            k = sched_dt.strftime("%Y-%m-%d %H:%M")
            slot_map.setdefault(k, []).append(title)

    recent_24h.sort(key=lambda x: x["processed"], reverse=True)

    # 3. Today & Tomorrow Opsi A schedule + 7-day empty slot check
    today_dt = now_wib.replace(hour=0, minute=0, second=0, microsecond=0)
    today_tomorrow_rows: List[Dict[str, str]] = []
    empty_next_7d: List[str] = []

    for d_off in range(0, 7):
        day_dt = today_dt + timedelta(days=d_off)
        day_str = day_dt.strftime("%Y-%m-%d")
        for hr, mn in OPSI_A_SLOTS:
            cand = day_dt.replace(hour=hr, minute=mn, second=0, microsecond=0)
            key = f"{day_str} {hr:02d}:{mn:02d}"
            titles = slot_map.get(key, [])
            if d_off < 2:
                today_tomorrow_rows.append({
                    "when": cand.strftime("%a %d/%m %H:%M"),
                    "status": "TERISI" if titles else ("LEWAT" if cand <= now_wib else "KOSONG"),
                    "title": titles[0][:68] if titles else ("-" if cand <= now_wib else "⚠️ Belum ada video di slot ini"),
                })
            if cand > now_wib and not titles:
                empty_next_7d.append(cand.strftime("%d/%m %H:%M WIB"))

    # 4. Drive queues
    queue_counts: Dict[str, int] = {}
    folder_defs = [
        ("01_Antrian_NotebookLM", DRIVE_QUEUE_FOLDER, None),
        ("05_Antrian_Gambar_Shorts", DRIVE_IMAGE_SHORTS_FOLDER, None),
        ("06_Antrian_Gambar_Dan_Audio", DRIVE_IMAGE_AUDIO_FOLDER, None),
        ("07_Antrian_Shorts_3_Menit", DRIVE_SHORTS_3MIN_FOLDER, None),
        ("Output_NotebookLM_Baru", "", NOTEBOOKLM_OUTPUT_FOLDER_ID),
    ]
    for label, fname, explicit_id in folder_defs:
        try:
            fid = explicit_id or ensure_drive_folder(drive, fname, root_id)
            res = drive.files().list(
                q=f"'{fid}' in parents and trashed = false",
                fields="files(id, name)",
                pageSize=100,
            ).execute(num_retries=2)
            queue_counts[label] = len(res.get("files", []))
        except Exception:
            queue_counts[label] = -1

    # 5. Automation counters from history
    cached_vids = hist.get("cached_youtube_videos", [])
    total_cached = len(cached_vids)
    audited_6b = len(hist.get("yt_agent_audited_video_ids", []))
    lynk_ids = set(hist.get("lynk_id_added_video_ids", []))
    for cv in cached_vids:
        if "bkab-game-edukasi.pages.dev" in str(cv.get("description") or "").lower():
            vid = str(cv.get("video_id") or "").strip()
            if vid:
                lynk_ids.add(vid)
    lynk_done = len(lynk_ids)
    lynk_remaining = max(0, total_cached - lynk_done)
    lynk_pct = (lynk_done / total_cached * 100.0) if total_cached > 0 else 0.0
    cleaned_ww = len(hist.get("cleaned_generic_wordwall_ids", []))
    upgraded_desc = len(hist.get("upgraded_full_desc_video_ids", []))
    replied_c = len(hist.get("replied_comment_ids", []))
    mod_bad = len(hist.get("moderated_bad_comment_ids", []))
    rev_m = len(hist.get("reverted_madrasah_video_ids", []))
    rev_p = len(hist.get("reverted_paibp_video_ids", []))

    return {
        "now_wib": now_wib.strftime("%A, %d %B %Y — %H:%M WIB"),
        "date_short": now_wib.strftime("%d %b %Y"),
        "channel": ch_stats,
        "recent_24h": recent_24h,
        "future_count": future_count,
        "today_tomorrow_rows": today_tomorrow_rows,
        "empty_next_7d": empty_next_7d,
        "queue_counts": queue_counts,
        "metrics": {
            "total_cached": total_cached,
            "audited_6b": audited_6b,
            "lynk_done": lynk_done,
            "lynk_remaining": lynk_remaining,
            "lynk_pct": lynk_pct,
            "cleaned_ww": cleaned_ww,
            "upgraded_desc": upgraded_desc,
            "replied_comments": replied_c,
            "moderated_bad": mod_bad,
            "reverted_madrasah": rev_m,
            "reverted_paibp": rev_p,
        },
        "wordwall": _load_wordwall_stats(),
        "safety_audit": _audit_duplicates_and_policy_risks(hist),
    }


def _build_youtube_agent_advice(data: Dict[str, Any]) -> List[str]:
    """
    Menyusun saran & masukan berbasis temuan nyata `youtube-agent` (`yt-retention`, `yt-title`,
    `yt-seo`, `yt-plan`, `yt-human`) untuk channel Islamic K1 — 100% gratis (0 kredit).
    """
    tips: List[str] = []
    empty_7d = data["empty_next_7d"]
    if empty_7d:
        tips.append(
            f"<b>[yt-plan] Slot Kosong 7 Hari ke Depan ({len(empty_7d)} slot):</b> "
            f"Terdekat kosong di <b>{empty_7d[0]}</b>. Pertimbangkan menarik maju video pelajaran lain atau menambah stok Shorts 07."
        )
    else:
        tips.append(
            "<b>[yt-plan] Jadwal 7 Hari ke Depan Penuh Rapi:</b> "
            "Semua 6 slot Opsi A (05:00, 06:30, 12:00, 15:30, 19:00, 20:30 WIB) sudah terisi rapi — tetap ramah batas 3 notifikasi lonceng YouTube per 24 jam."
        )

    tips.append(
        "<b>[yt-retention] Perkuat 15 Detik Pertama:</b> "
        "Dari analisis YouTube Studio terakhir, ~80–85% penonton keluar di 15–20 detik awal karena pembukaan yang lambat. "
        "Pastikan video baru langsung masuk ke pertanyaan/manfaat inti sejak detik ke-1 (tanpa basa-basi panjang)."
    )
    tips.append(
        "<b>[yt-title] Uji 60 Karakter Pertama di Layar HP:</b> "
        "Pada video Shorts & edukasi baru, taruh kata kunci/hook terkuat di 55–60 karakter awal agar tidak terpotong di HP. "
        "Judul reguler (MI/MTs/MA & PAIBP) tetap dipertahankan persis sesuai aturan channel."
    )
    tips.append(
        "<b>[yt-seo] Verifikasi Chapter & Link Wordwall Spesifik:</b> "
        f"Audit otomatis `Step 6B` sudah memverifikasi <b>{data['metrics']['audited_6b']}</b> video. "
        "Setiap kali kuis Wordwall baru selesai dibuat, `Step 6B` akan otomatis menyisipkan link spesifiknya (`/resource/&lt;id&gt;/&lt;slug&gt;`) ke deskripsi video terkait."
    )

    ww_pend = data["wordwall"]["pending_queue"]
    if ww_pend > 0:
        tips.append(
            f"<b>[Wordwall]</b> Masih ada <b>{ww_pend} topik kuis</b> di antrian. "
            "Melanjutkan kuis *Fikih 11–12 MA* lalu *Akidah Akhlak* akan meningkatkan interaksi & waktu tonton pelajar di website `bkab-game-edukasi`."
        )

    # Opsional: tambah 1 saran strategis dinamis via Gemini Flash gratis jika key tersedia
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
            )
            prompt = (
                f"Sebagai konsultan YouTube edukasi Islami (Islamic K1), berikan 1 saran praktis singkat (maks 2 kalimat Bahasa Indonesia, "
                f"hangat, alami, tanpa janji hadiah) berdasarkan data pagi ini: subscriber={data['channel']['subs']}, "
                f"total views={data['channel']['views']}, upload 24 jam={len(data['recent_24h'])}, "
                f"slot kosong 7 hari={len(empty_7d)}, antrian Drive={data['queue_counts']}."
            )
            resp = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.4),
            )
            ai_tip = (resp.text or "").strip().replace("\n", " ")
            if len(ai_tip) >= 20:
                tips.append(f"<b>[Saran AI Hari Ini]</b> {ai_tip[:380]}")
        except Exception:
            pass

    return tips


def build_email_html(data: Dict[str, Any], tips: List[str]) -> str:
    ch = data["channel"]
    m = data["metrics"]
    ww = data["wordwall"]
    sa = data.get("safety_audit", {"dup_groups_count": 0, "dup_extra_total": 0, "dup_groups": [], "policy_risks_count": 0, "policy_risks": []})

    if sa["dup_groups_count"] > 0:
        dup_html = "".join(
            f"<li style='margin:3px 0'><b>x{g['count']}</b> — {g['title']} "
            f"<span style='color:#6b7280;font-size:11px'>({', '.join(g['ids'][:4])}{'...' if len(g['ids']) > 4 else ''})</span></li>"
            for g in sa["dup_groups"][:10]
        )
        if sa["dup_groups_count"] > 10:
            dup_html += f"<li style='color:#6b7280'>...dan {sa['dup_groups_count'] - 10} grup duplikat lainnya.</li>"
    else:
        dup_html = "<li style='color:#0f766e'>✅ Tidak ada video duplikat yang terdeteksi!</li>"

    if sa["policy_risks_count"] > 0:
        pol_html = "".join(
            f"<li style='margin:3px 0'><b>{r['id']}</b> ({r['title']}): {r['issues']}</li>"
            for r in sa["policy_risks"][:8]
        )
    else:
        pol_html = "<li style='color:#0f766e'>✅ Tidak ada potensi pelanggaran kebijakan YouTube yang terdeteksi!</li>"

    # Recent 24h rows
    if data["recent_24h"]:
        recent_html = "".join(
            f"<tr><td style='padding:6px 8px;border-bottom:1px solid #e5e7eb'>{r['processed']}</td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb'>{r['title'][:70]}</td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb'>{r['scheduled']}</td></tr>"
            for r in data["recent_24h"][:15]
        )
    else:
        recent_html = (
            "<tr><td colspan='3' style='padding:10px 8px;color:#64748b'>"
            "Tidak ada video baru yang diupload dari Drive dalam 24 jam terakhir (antrian kosong atau sedang menunggu file baru).</td></tr>"
        )

    # Today/Tomorrow schedule
    sched_rows = "".join(
        f"<tr><td style='padding:5px 8px;border-bottom:1px solid #e5e7eb;white-space:nowrap'><b>{r['when']}</b></td>"
        f"<td style='padding:5px 8px;border-bottom:1px solid #e5e7eb;color:{'#0f766e' if r['status']=='TERISI' else ('#b91c1c' if r['status']=='KOSONG' else '#64748b')}'>"
        f"{r['status']}</td>"
        f"<td style='padding:5px 8px;border-bottom:1px solid #e5e7eb'>{r['title']}</td></tr>"
        for r in data["today_tomorrow_rows"]
    )

    queue_html = "".join(
        f"<li style='margin:3px 0'><b>{k}</b>: {('Gagal baca' if v < 0 else f'{v} file')}</li>"
        for k, v in data["queue_counts"].items()
    )

    tips_html = "".join(f"<li style='margin:7px 0;line-height:1.5'>{t}</li>" for t in tips)

    next_ww = ", ".join(ww["next_items"]) if ww["next_items"] else "Akidah Akhlak Kelas 2 MI"

    return f"""<!DOCTYPE html>
<html lang="id">
<head><meta charset="utf-8"><title>Laporan Pagi Islamic K1</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:Segoe UI,Arial,sans-serif;color:#1f2937">
  <div style="max-width:680px;margin:20px auto;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb">
    <div style="background:linear-gradient(135deg,#065f46,#0f766e);padding:20px 24px;color:#ffffff">
      <h2 style="margin:0 0 4px 0;font-size:20px">Assalamu'alaikum — Laporan Pagi Islamic K1</h2>
      <div style="font-size:13px;opacity:0.9">{data['now_wib']} • Otomatis 24/7 (Rp 0)</div>
    </div>

    <div style="padding:20px 24px">
      <h3 style="margin:0 0 10px 0;color:#065f46;font-size:16px">1. Statistik Channel YouTube Saat Ini</h3>
      <table style="width:100%;border-collapse:collapse;margin-bottom:18px;text-align:center">
        <tr>
          <td style="background:#ecfdf5;padding:12px;border-radius:8px;width:25%">
            <div style="font-size:11px;color:#047857">SUBSCRIBER</div>
            <div style="font-size:19px;font-weight:700;color:#064e3b">{ch['subs']}</div>
          </td>
          <td style="width:2%"></td>
          <td style="background:#eff6ff;padding:12px;border-radius:8px;width:25%">
            <div style="font-size:11px;color:#1d4ed8">TOTAL VIEWS</div>
            <div style="font-size:19px;font-weight:700;color:#1e3a8a">{ch['views']}</div>
          </td>
          <td style="width:2%"></td>
          <td style="background:#fefce8;padding:12px;border-radius:8px;width:25%">
            <div style="font-size:11px;color:#a16207">VIDEO CHANNEL</div>
            <div style="font-size:19px;font-weight:700;color:#713f12">{ch['videos']}</div>
          </td>
          <td style="width:2%"></td>
          <td style="background:#f5f3ff;padding:12px;border-radius:8px;width:19%">
            <div style="font-size:11px;color:#6d28d9">TERJADWAL</div>
            <div style="font-size:19px;font-weight:700;color:#4c1d95">{data['future_count']}</div>
          </td>
        </tr>
      </table>

      <h3 style="margin:16px 0 8px 0;color:#065f46;font-size:16px">2. Aktivitas Otomatis 24 Jam Terakhir</h3>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:12px">
        <thead>
          <tr style="background:#f1f5f9;text-align:left">
            <th style="padding:6px 8px">Waktu Proses</th>
            <th style="padding:6px 8px">Judul Video</th>
            <th style="padding:6px 8px">Jadwal Tayang</th>
          </tr>
        </thead>
        <tbody>{recent_html}</tbody>
      </table>

      <p style="font-size:13px;color:#374151;line-height:1.6;margin:10px 0 18px 0">
        <b>Progres Sistem Otomatis Keseluruhan:</b><br>
        • Audit &amp; Poles `Step 6B` (SEO/Chapters/Humanizer): <b>{m['audited_6b']}</b> video terverifikasi<br>
        • Link Game Edukasi (<code>bkab-game-edukasi.pages.dev</code> + <code>lynk.id/islamick1</code>): <b>{m['lynk_done']} / {m['total_cached']}</b> video ({m['lynk_pct']:.1f}%) — sisa <b>{m['lynk_remaining']}</b> video diproses otomatis bertahap<br>
        • Deskripsi lengkap &amp; Buku Mengaji: <b>{m['upgraded_desc']}</b> video<br>
        • Pembersihan link Wordwall generik (`teacher/35799213`): <b>{m['cleaned_ww']}</b> video<br>
        • Komentar dibalas otomatis: <b>{m['replied_comments']}</b> | Komentar buruk ditolak: <b>{m['moderated_bad']}</b><br>
        • Judul dikembalikan ke MI/MTs/MA: <b>{m['reverted_madrasah']}</b> | PAIBP: <b>{m['reverted_paibp']}</b>
      </p>

      <h3 style="margin:16px 0 8px 0;color:#065f46;font-size:16px">3. Jadwal Tayang Opsi A (Hari Ini &amp; Besok)</h3>
      <table style="width:100%;border-collapse:collapse;font-size:12.5px;margin-bottom:16px">
        <tbody>{sched_rows}</tbody>
      </table>

      <h3 style="margin:16px 0 8px 0;color:#065f46;font-size:16px">4. Status Antrian Google Drive &amp; Wordwall</h3>
      <ul style="font-size:13px;margin:4px 0 10px 18px;padding:0">{queue_html}</ul>
      <p style="font-size:13px;margin:6px 0 16px 0">
        🎮 <b>Wordwall:</b> <b>{ww['total_mapped']}</b> aktivitas terpetakan ({ww['fikih_mapped']} bab Fikih) • Sisa antrian kuis: <b>{ww['pending_queue']}</b> (berikutnya: {next_ww}).
      </p>

      <h3 style="margin:16px 0 8px 0;color:#065f46;font-size:16px">5. Deteksi Duplikat &amp; Risiko Pelanggaran YouTube</h3>
      <div style="background:{'#fef2f2' if (sa['dup_groups_count'] or sa['policy_risks_count']) else '#ecfdf5'};border:1px solid {'#fca5a5' if (sa['dup_groups_count'] or sa['policy_risks_count']) else '#6ee7b7'};border-radius:8px;padding:12px 14px;font-size:12.5px;margin-bottom:16px">
        <b>Video Duplikat:</b> {sa['dup_groups_count']} grup ({sa['dup_extra_total']} salinan berlebih)
        <ul style="margin:4px 0 8px 18px;padding:0">{dup_html}</ul>
        <b>Risiko Kebijakan / Batas YouTube:</b> {sa['policy_risks_count']} video
        <ul style="margin:4px 0 0 18px;padding:0">{pol_html}</ul>
      </div>

      <h3 style="margin:16px 0 8px 0;color:#065f46;font-size:16px">6. Saran &amp; Masukan Strategis (youtube-agent)</h3>
      <ul style="font-size:13px;margin:4px 0 18px 18px;padding:0">{tips_html}</ul>

      <div style="background:#fffbeb;border:1px solid #fcd34d;border-radius:8px;padding:14px 16px;font-size:13px;line-height:1.55">
        <b style="color:#92400e">✅ Tugas yang Menunggu Persetujuan / Login Anda Pagi Ini:</b>
        <ol style="margin:6px 0 0 18px;padding:0">
          <li><b>Lanjut Kuis Wordwall:</b> {next_ww} (perlu login browser di sesi Antigravity).</li>
          <li><b>Lanjut Batch Thumbnail Disney/Comic:</b> Sisa <b>86 video</b> IPAS &amp; Pancasila yang belum punya thumbnail kustom (serta mapel lain yang belum diberi thumbnail).</li>
          <li><b>Cek 1 ID video website `bkab-game-edukasi`:</b> <code>zAVCgLmCY_I</code> (<i>Tafsir Surat Al-Muthaffifin</i>) tidak ditemukan di YouTube API.</li>
        </ol>
      </div>

      <p style="font-size:11.5px;color:#6b7280;margin:18px 0 0 0;text-align:center">
        Dikirim otomatis setiap hari pukul 06:00 WIB oleh <b>Islamic K1 Cloud Automation</b> (100% Gratis / Rp 0).<br>
        Wassalamu'alaikum Warahmatullahi Wabarakatuh.
      </p>
    </div>
  </div>
</body>
</html>"""


def send_email_smtp(recipient: str, subject: str, html_body: str, plain_body: str) -> Tuple[bool, str]:
    sender = os.environ.get("GMAIL_SENDER", "").strip() or recipient
    app_pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip().replace(" ", "")
    if not app_pw:
        return False, "Secret GMAIL_APP_PASSWORD belum diatur di GitHub Secrets."

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Islamic K1 Automation <{sender}>"
    msg["To"] = recipient
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ctx, timeout=30) as server:
        server.login(sender, app_pw)
        server.sendmail(sender, [recipient], msg.as_string())
    return True, f"Email berhasil dikirim ke {recipient} melalui Gmail SMTP ({sender})."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Simpan preview HTML lokal tanpa mengirim email")
    ap.add_argument("--out-html", default="daily_report_preview.html")
    args = ap.parse_args()

    recipient = os.environ.get("REPORT_RECIPIENT_EMAIL", DEFAULT_RECIPIENT).strip() or DEFAULT_RECIPIENT
    data = _collect_channel_and_drive_data()
    tips = _build_youtube_agent_advice(data)
    html_body = build_email_html(data, tips)
    plain_body = (
        f"Laporan Pagi Islamic K1 ({data['now_wib']})\n"
        f"Subscriber: {data['channel']['subs']} | Views: {data['channel']['views']} | Video: {data['channel']['videos']}\n"
        f"Upload 24 jam terakhir: {len(data['recent_24h'])} video | Terjadwal ke depan: {data['future_count']} video\n"
        f"Slot kosong 7 hari ke depan: {len(data['empty_next_7d'])}\n"
        f"Wordwall terpetakan: {data['wordwall']['total_mapped']} aktivitas | Sisa antrian: {data['wordwall']['pending_queue']}\n"
        f"Buka versi HTML email ini untuk tampilan lengkap & saran strategis."
    )
    subject = f"Laporan Pagi Islamic K1 — {data['date_short']} ({len(data['recent_24h'])} Upload 24 Jam)"

    if args.dry_run:
        with open(args.out_html, "w", encoding="utf-8") as f:
            f.write(html_body)
        print(f"[DRY-RUN OK] Preview HTML tersimpan di: {args.out_html}")
        print(f"Subject: {subject}")
        print(plain_body)
        return

    ok, msg = send_email_smtp(recipient, subject, html_body, plain_body)
    if ok:
        print(f"[EMAIL OK] {msg}")
    else:
        print(f"[EMAIL BELUM AKTIF] {msg}")
        with open(args.out_html, "w", encoding="utf-8") as f:
            f.write(html_body)
        print(f"Preview HTML disimpan di {args.out_html}. Tambahkan secret GMAIL_APP_PASSWORD (dan opsional GMAIL_SENDER) di repo GitHub agar email terkirim otomatis setiap 06:00 WIB.")


if __name__ == "__main__":
    main()
