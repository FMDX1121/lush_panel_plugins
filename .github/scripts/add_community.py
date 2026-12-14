"""
解析 Issue 表单 body，提取字段，下载 manifest，写入 community/index.json
"""
import os
import re
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

INDEX_PATH = Path("community/index.json")

# Issue Forms 的 body 是 markdown，格式：
# ### 字段名\n\n内容\n\n### 下一个字段\n\n内容
SECTION_RE = re.compile(r'^###\s+(.+?)\s*$', re.MULTILINE)


def parse_body(body: str) -> dict:
    fields = {}
    sections = SECTION_RE.split(body)
    # sections = [intro, name1, content1, name2, content2, ...]
    for i in range(1, len(sections), 2):
        if i + 1 >= len(sections):
            break
        key = sections[i].strip()
        val = sections[i + 1].strip()
        # 去掉 "No response" 占位
        if val in ("_No response_", "No response", ""):
            val = ""
        fields[key] = val
    return fields


def fetch_manifest(url: str) -> dict:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LushPanel-Bot/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"拉取 manifest 失败: {e}")
        return {}


def main():
    body = os.environ.get("ISSUE_BODY", "")
    issue_num = os.environ.get("ISSUE_NUMBER", "")

    fields = parse_body(body)
    plugin_id = fields.get("插件 ID", "").strip()
    repo_url = fields.get("仓库地址", "").strip()
    download_url = fields.get("下载地址", "").strip()
    manifest_url = fields.get("manifest.json 地址", "").strip()

    if not all([plugin_id, repo_url, download_url, manifest_url]):
        print("缺少必填字段，跳过")
        raise SystemExit(1)

    manifest = fetch_manifest(manifest_url)

    entry = {
        "id": plugin_id,
        "name": manifest.get("name", plugin_id),
        "description": manifest.get("description", ""),
        "author": manifest.get("author", ""),
        "version": manifest.get("version", ""),
        "repo_url": repo_url,
        "download_url": download_url,
        "tags": [],
        "verified": False,
        "submitted_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "issue_number": issue_num,
    }

    # 读现有索引
    if INDEX_PATH.is_file():
        try:
            with open(INDEX_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {"version": 1, "updated_at": "", "plugins": []}
    else:
        data = {"version": 1, "updated_at": "", "plugins": []}

    # 去重（同 id 替换）
    plugins = [p for p in data.get("plugins", []) if p.get("id") != plugin_id]
    plugins.append(entry)

    data["plugins"] = plugins
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已添加 {plugin_id} 到社区索引")


if __name__ == "__main__":
    main()
