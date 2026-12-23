#!/usr/bin/env python3
"""听歌识曲（ShazamIO）与完整版拉取（musicdl）辅助脚本。

用法:
  python3 identify_and_download.py identify <音频文件>
  python3 identify_and_download.py search "<歌名> <歌手>" [--source KuwoMusicClient]
  python3 identify_and_download.py download "<歌名> <歌手>" [--artist Fancy] [--title "Go West"]
                                    [--out /workspace/downloads] [--mp3-only]
  python3 identify_and_download.py verify <音频文件>
"""
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys


def cmd_identify(path: str) -> dict:
    from shazamio import Shazam

    async def run():
        s = Shazam()
        try:
            return await s.recognize(path)
        finally:
            await s.close()

    r = asyncio.run(run()) or {}
    t = r.get("track") or {}
    out = {
        "title": t.get("title"),
        "artist": t.get("subtitle"),
        "shazam_url": (t.get("share") or {}).get("href"),
        "matches": r.get("matches") or [],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return out


def _search(keyword: str, sources: list[str]):
    from musicdl import musicdl

    client = musicdl.MusicClient(music_sources=sources)
    return client, client.search(keyword)


def cmd_search(keyword: str, sources: list[str]):
    _, result = _search(keyword, sources)
    for src, items in result.items():
        for s in items:
            d = (getattr(s, "raw_data", None) or {}).get("search") or {}
            print(
                f"{src} | {d.get('NAME') or s.song_name} - {d.get('ARTIST') or s.singers}"
                f" | {s.duration} | id={s.identifier} | album={d.get('ALBUM') or s.album}"
            )
    return result


def _safe(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", text or "").strip(" ._")


def cmd_download(keyword: str, artist: str, title: str, out: str, sources: list[str], mp3_only: bool):
    os.makedirs(out, exist_ok=True)
    client, result = _search(keyword, sources)
    hits = []
    for src, items in result.items():
        for s in items:
            d = (getattr(s, "raw_data", None) or {}).get("search") or {}
            name = (d.get("NAME") or s.song_name or "").strip().lower()
            singer = (d.get("ARTIST") or s.singers or "").strip().lower()
            if title and name != title.strip().lower():
                continue
            if artist and artist.strip().lower() not in singer:
                continue
            hits.append((src, s))
    if not hits:
        raise SystemExit("未找到精确匹配的歌曲，请先运行 search 确认关键词")

    src, song = hits[0]
    # 指定输出目录
    client.work_dirs[src] = out
    song.work_dir = out
    downloaded = client.download({src: [song]})
    if not downloaded:
        raise SystemExit("下载失败")

    saved = downloaded[0]._save_path
    print("SOURCE_FILE:", saved)
    if saved.lower().endswith(".flac") or mp3_only:
        mp3 = os.path.join(out, f"{_safe(artist or song.singers)} - {_safe(title or song.song_name)}.mp3")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", saved,
                "-c:a", "libmp3lame", "-b:a", "320k",
                "-metadata", f"title={title or song.song_name}",
                "-metadata", f"artist={artist or song.singers}",
                "-metadata", f"album={song.album or ''}",
                mp3,
            ],
            check=True,
        )
        print("MP3_FILE:", mp3)
        saved = mp3
    cmd_verify(saved)
    return saved


def cmd_verify(path: str):
    info = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,format_name,bit_rate",
            "-show_entries", "stream=codec_name,sample_rate,channels",
            "-of", "json", path,
        ],
        text=True,
    )
    d = json.loads(info)
    fmt = d["format"]
    stream = (d.get("streams") or [{}])[0]
    print("FORMAT:", fmt.get("format_name"), "| CODEC:", stream.get("codec_name"),
          "| DURATION:", fmt.get("duration"), "s | BITRATE:", fmt.get("bit_rate"),
          "| SAMPLE_RATE:", stream.get("sample_rate"), "| CHANNELS:", stream.get("channels"))
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"],
                       capture_output=True, text=True)
    print("DECODE_CHECK:", "OK" if p.returncode == 0 and not p.stderr.strip() else "WARN: " + p.stderr.strip()[:300])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("identify")
    p1.add_argument("path")
    p2 = sub.add_parser("search")
    p2.add_argument("keyword")
    p2.add_argument("--source", default="KuwoMusicClient,QQMusicClient,NeteaseMusicClient")
    p3 = sub.add_parser("download")
    p3.add_argument("keyword")
    p3.add_argument("--artist", default="")
    p3.add_argument("--title", default="")
    p3.add_argument("--out", default="/workspace/downloads")
    p3.add_argument("--source", default="KuwoMusicClient,QQMusicClient,NeteaseMusicClient")
    p3.add_argument("--mp3-only", action="store_true")
    p4 = sub.add_parser("verify")
    p4.add_argument("path")
    a = ap.parse_args()
    sources = [s.strip() for s in getattr(a, "source", "").split(",") if s.strip()]
    if a.cmd == "identify":
        cmd_identify(a.path)
    elif a.cmd == "search":
        cmd_search(a.keyword, sources)
    elif a.cmd == "download":
        cmd_download(a.keyword, a.artist, a.title, a.out, sources, a.mp3_only)
    elif a.cmd == "verify":
        cmd_verify(a.path)


if __name__ == "__main__":
    main()
