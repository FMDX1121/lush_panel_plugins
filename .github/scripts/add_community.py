"""
解析 Issue 表单，自动推导 manifest 和 download_url，写入 community/index.json
含冲突检测：同仓库允许更新，异仓库拒绝，official 已收录拒绝
"""
import os
import re
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

INDEX_PATH = Path("community/index.json")
OFFICIAL_PATH = Path("official/index.json")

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


def fetch_default_branch(owner: str, repo: str) -> str:
    """通过 GitHub API 查默认分支；失败回退 main"""
    url = f"https://api.github.com/repos/{owner}/{repo}"
    data = http_get(url)
    if data:
        try:
            return json.loads(data.decode()).get("default_branch", "main")
        except Exception:
            pass
    return "main"


def fetch_manifest(owner: str, repo: str) -> dict | None:
    branch = fetch_default_branch(owner, repo)
    candidates = [branch]
    for b in ("main", "master"):
        if b not in candidates:
            candidates.append(b)
    for b in candidates:
        url = f"https://raw.githubusercontent.com/{owner}/{repo}/{b}/manifest.json"
        data = http_get(url)
        if data:
            try:
                return json.loads(data.decode("utf-8"))
            except Exception as e:
                print(f"  manifest 解析失败 ({b}): {e}")
    return None


def load_official_ids() -> set:
    if not OFFICIAL_PATH.is_file():
        return set()
    try:
        with open(OFFICIAL_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {p.get("id") for p in data.get("plugins", []) if p.get("id")}
    except Exception:
        return set()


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
        print("无法获取 manifest.json（尝试了默认分支 / main / master）")
        raise SystemExit(1)

    plugin_id = manifest.get("id", "").strip()
    if not plugin_id:
        print("manifest.json 缺少 id")
        raise SystemExit(1)

    # ========== 冲突检测 ==========
    official_ids = load_official_ids()
    if plugin_id in official_ids:
        print(f"id '{plugin_id}' 已在官方索引中，不允许社区重复提交")
        raise SystemExit(1)

    # 读现有 community 索引
    if INDEX_PATH.is_file():
        try:
            with open(INDEX_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {"version": 1, "updated_at": "", "plugins": []}
    else:
        data = {"version": 1, "updated_at": "", "plugins": []}

    existing = next(
        (p for p in data.get("plugins", []) if p.get("id") == plugin_id),
        None,
    )
    if existing and (existing.get("repo_url") or "").rstrip("/") != repo_url.rstrip("/"):
        print(f"id '{plugin_id}' 已被 {existing.get('repo_url')} 收录，来源不同，拒绝覆盖")
        print("   如确需接管，请联系管理员处理")
        raise SystemExit(1)

    # ========== 组装条目 ==========
    download_url = (
        download_url_override
        or manifest.get("download_url")
        or f"https://github.com/{owner}/{repo}/releases/latest/download/plugin.zip"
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

    plugins = [p for p in data.get("plugins", []) if p.get("id") != plugin_id]
    plugins.append(entry)
    data["plugins"] = plugins
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已{'更新' if existing else '添加'} {plugin_id} v{entry['version']} 到社区索引")


if __name__ == "__main__":
    main()
