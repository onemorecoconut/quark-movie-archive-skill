#!/usr/bin/env python3
"""Triage feature-film metadata from one filtered Quark share result on stdin."""
import argparse
import json
import re
import sys
import unicodedata

VIDEO = set("mkv mp4 mov avi m4v ts m2ts wmv flv webm mpg mpeg rmvb vob".split())
SUB = set("ass ssa srt vtt sub idx sup smi".split())
EXTRA = re.compile(r"预告|預告|花絮|片段|试看|試看|抢先看|解说|解說|幕后|幕後|样片|样本|"
                   r"混剪|片头曲|片尾曲|宣传片|宣傳片|(?:^|[^a-z])(?:trailers?|teaser|sample|"
                   r"preview|clip|featurette|extras?|behind[\W_]+the[\W_]+scenes)(?![a-z])")
EPISODE = re.compile(r"短剧|短劇|微剧|微短劇|全\s*\d+\s*[集話话]|第\s*[0-9一二三四五六七八九十百]+\s*[集話话季]|"
                     r"\d+\s*集(?:全|完)?|(?:^|[^a-z])(?:s\d{1,2}[\W_]*e\d{1,4}|ep?\d{1,4}|season[\W_]*\d+)(?!\d)")
YEAR = re.compile(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)")
PART = re.compile(r"(?:^|[^a-z])(?:cd|disc|part|pt)[\W_]*\d+|[上下][部集篇]")
REMASTER = re.compile(r"修复|修復|重映|修版|重制|重製|remaster|restor|re-release")
CUT = re.compile(r"剪辑版|剪輯版|导演版|導演版|director['’]?s?[\W_]+cut|加长版|加長版|extended[\W_]+cut")
RESOLUTION = re.compile(r"(?<!\d)\d{3,4}\s*[x×*]\s*\d{3,4}(?!\d)")


def clean(value):
    return unicodedata.normalize("NFKC", value).casefold()


def title_pattern(title):
    pieces = [re.escape(c) for c in clean(title) if c.isalnum()]
    if not pieces:
        raise ValueError("片名缺少可识别的文字")
    # Keep short titles from matching inside unrelated longer titles.
    return re.compile(r"(?<![^\W_])" + r"[\W_]*".join(pieces)
                      + r"(?=(?:18|19|20)\d{2}(?!\d)|(?![^\W_]))")


def year_set(stem, patterns):
    # A title such as 2046 can itself look like a release year.
    for pattern in patterns:
        stem = pattern.sub(" ", stem, count=1)
    return set(YEAR.findall(RESOLUTION.sub(" ", stem)))


def classify(item, patterns, year, folder):
    name = item["filename"]
    stem, _, ext = clean(name).rpartition(".")
    kind = str(item.get("file_type", ""))
    if kind == "0":
        return "directory", "需核对目录中的实际文件"
    if kind != "1":
        return "review", "文件类型不明确"
    if ext in SUB:
        return "subtitle", "待匹配正片、版本和语言"
    if ext not in VIDEO:
        return "other", "非已识别视频"
    context = folder + " " + stem
    if EXTRA.search(context):
        return "exclude", "预告、片段或附加内容标记"
    if EPISODE.search(context):
        return "exclude", "有分集或短剧标记"
    years = year_set(stem, patterns)
    if years and year not in years and not REMASTER.search(stem):
        return "exclude", "文件名年份与目标冲突"
    if years - {year} or year_set(folder, patterns) - {year}:
        return "review", "多年份、修复版或目录年份需复核"
    if not item.get("fid") or not str(item.get("size", "")).isdigit() or int(item["size"]) <= 0:
        return "review", "缺少有效大小或文件标识"
    if PART.search(stem):
        return "review", "可能是分卷或续集"
    if CUT.search(context):
        return "review", "核对剪辑版本"
    if not any(p.search(stem) for p in patterns):
        return "review", "文件名未命中已核对的片名"
    if year not in years:
        return "review", "文件名缺少目标年份"
    return "candidate", "片名和年份有命中，仍须核对影片身份和版本"


def screen(records, titles, year, folder=""):
    results = [r for r in records if isinstance(r, dict) and r.get("type") == "result"]
    if len(results) != 1 or results[0].get("code") != 0:
        raise ValueError("需要单次成功的分享查询")
    result = results[0]
    if result.get("action") not in ("share-detail", "share-search"):
        raise ValueError("只接受分享详情或分享内搜索")
    data = result.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise ValueError("缺少实际文件列表")
    patterns = [title_pattern(t) for t in sorted(titles, key=len, reverse=True)]
    rows = []
    for i, item in enumerate(data["files"], 1):
        if not isinstance(item, dict) or not isinstance(item.get("filename"), str):
            raise ValueError("文件列表格式不完整")
        group, reason = classify(item, patterns, year, clean(folder))
        rows.append({"index": i, "filename": item["filename"], "size": item.get("size"),
                     "group": group, "reason": reason})
    return {"scope": "仅当前页，未播放，未转存", "items": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", action="append", required=True, help="repeat for verified aliases")
    parser.add_argument("--year", required=True)
    parser.add_argument("--folder", default="", help="immediate containing directory, if known")
    args = parser.parse_args()
    if not YEAR.fullmatch(args.year):
        parser.error("请传入四位首映年份")
    try:
        records = [json.loads(line) for line in sys.stdin if line.strip()]
        print(json.dumps(screen(records, args.title, args.year, args.folder), ensure_ascii=False))
    except (ValueError, TypeError):
        print("无法核验。请检查片名及单次分享查询结果，勿据此转存。", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
