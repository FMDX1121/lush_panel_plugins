"""
关闭带 added 标签的 Issue 时，从 community/index.json 移除对应条目
按 issue_number 匹配
"""
import os
import json
from datetime import datetime, timezone
from pathlib import Path

INDEX_PATH = Path("community/index.json")


def main():
    issue_num = os.environ.get("ISSUE_NUMBER", "")
    if not issue_num:
        print("缺少 ISSUE_NUMBER")
        raise SystemExit(1)

    if not INDEX_PATH.is_file():
        print("community/index.json 不存在")
        return

    try:
        with open(INDEX_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"读取索引失败: {e}")
        raise SystemExit(1)

    plugins = data.get("plugins", [])
    before = len(plugins)
    plugins = [
        p for p in plugins
        if str(p.get("issue_number", "")) != str(issue_num)
    ]
    removed = before - len(plugins)

    if removed == 0:
        print(f"Issue #{issue_num} 对应的插件不在索引中，无需移除")
        return

    data["plugins"] = plugins
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"已移除 Issue #{issue_num} 对应的 {removed} 个插件条目")


if __name__ == "__main__":
    main()
