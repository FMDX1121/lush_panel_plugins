"""
解析 Issue 表单，自动推导 manifest 和 download_url，写入 community/index.json
"""
import os
import re
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

INDEX_PATH = Path("community/index.json")

SECTION_RE = re.compile(r'^###\s+(.+?)\s*$', re.MULTILINE)
GH_REPO_RE = re.compile(r'^https?://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$')


def parse_body(body: str) -> dict:
    fields = {}
    sections = SECTION_RE.split(body)
    for i in range(1, len(sections), 2):
        if i + 1 >= len(sections):
            break
        key = sections[i].strip()
        val = sections[i + 1].strip()
        if val in ("_No response_", "No response", ""):
            val = ""
        fields[key] = val
    return fields


def http_get(url: str, timeout: int = 15) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LushPanel-Bot/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception as e:
        print(f"  GET 失败 {url}: {e}")
        return None


def fetch_manifest(owner: str, repo: str) -> dict | None:
    """尝试 main / master 分支的根目录 manifest.json"""
    for branch in ("main", "master"):
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/manifest.json"
        data = http_get(url)
        if data:
            try:
                return json.loads(data.decode("utf-8"))
            except Exception as e:
                print(f"  manifest 解析失败 ({branch}): {e}")
    return None


def derive_download_url(owner: str, repo: str, manifest: dict) -> str:
    """优先级：manifest 里的 download_url > 默认 release 命名"""
    if manifest.get("download_url"):
        return manifest["download_url"]
    # 默认：{repo}/releases/latest/download/plugin.zip
    # 如果 manifest 里 id 存在，也尝试 {id}.zip 作为回退提示
    return f"https://github.com/{owner}/{repo}/releases/latest/download/plugin.zip"


def main():
    body = os.environ.get("ISSUE_BODY", "")
    issue_num = os.environ.get("ISSUE_NUMBER", "")

    fields = parse_body(body)
    repo_url = fields.get("仓库地址", "").strip()
    download_url_override = fields.get("下载地址（可选）", "").strip()

    if not repo_url:
        print("缺少仓库地址")
        raise SystemExit(1)

    m = GH_REPO_RE.match(repo_url)
    if not m:
        print(f"仓库地址格式不正确: {repo_url}")
        raise SystemExit(1)
    owner, repo = m.group(1), m.group(2)
    repo_url = f"https://github.com/{owner}/{repo}"

    print(f"仓库: {owner}/{repo}")

    manifest = fetch_manifest(owner, repo)
    if not manifest:
        print("无法获取 manifest.json（尝试了 main / master）")
        raise SystemExit(1)

    plugin_id = manifest.get("id", "").strip()
    if not plugin_id:
        print("manifest.json 缺少 id")
        raise SystemExit(1)

    download_url = (
        download_url_override
        or manifest.get("download_url")
        or derive_download_url(owner, repo, manifest)
    )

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

    # 读索引
    if INDEX_PATH.is_file():
        try:
            with open(INDEX_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {"version": 1, "updated_at": "", "plugins": []}
    else:
        data = {"version": 1, "updated_at": "", "plugins": []}

    # 去重
    plugins = [p for p in data.get("plugins", []) if p.get("id") != plugin_id]
    plugins.append(entry)
    data["plugins"] = plugins
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已添加 {plugin_id} v{entry['version']} 到社区索引")


if __name__ == "__main__":
    main()
