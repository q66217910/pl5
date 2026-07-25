#!/usr/bin/env python3
"""
排列五历史开奖数据抓取脚本
从中国体育彩票官方API自动获取历史数据，保存为 CSV 文件。

数据源：webapi.sporttery.cn（体彩官方API）
"""

import os
import sys
import time
import csv

import requests

# 脚本所在目录
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# 数据输出目录
DATA_DIR = os.path.join(SCRIPT_DIR, "..", "data")
DEFAULT_OUTPUT = os.path.join(DATA_DIR, "pl5_history.csv")

# 体彩官方 API
SPORTTERY_API = "https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"
GAME_NO = "350133"  # 排列五
PAGE_SIZE = 100  # API 每页最大返回条数

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.lottery.gov.cn/",
    "Accept": "application/json, text/plain, */*",
}


def ensure_data_dir():
    """确保数据目录存在"""
    os.makedirs(DATA_DIR, exist_ok=True)


def fetch_from_sporttery(max_pages: int = 200) -> list[dict]:
    """
    从体彩官方 API (webapi.sporttery.cn) 抓取排列五全部历史数据。
    每页最多返回 100 条，自动翻页直到获取全部数据。
    """
    results = []
    session = requests.Session()
    session.headers.update(HEADERS)

    page = 1
    total = None

    while page <= max_pages:
        params = {
            "gameNo": GAME_NO,
            "provinceId": "0",
            "pageSize": PAGE_SIZE,
            "pageNo": page,
        }

        try:
            resp = session.get(SPORTTERY_API, params=params, timeout=30)
            if resp.status_code != 200:
                print(f"[sporttery.cn] 第{page}页请求失败，状态码: {resp.status_code}")
                break

            data = resp.json()
            if not data.get("success"):
                print(f"[sporttery.cn] API 返回失败: {data.get('errorMessage')}")
                break

            value = data.get("value", {})
            items = value.get("list", [])

            if total is None:
                total = value.get("total", 0)
                print(f"[sporttery.cn] 共 {total} 条历史数据，开始抓取...")

            if not items:
                print(f"[sporttery.cn] 第{page}页无数据，抓取完成")
                break

            for item in items:
                issue = item.get("lotteryDrawNum", "")
                result_str = item.get("lotteryDrawResult", "")
                # 号码格式: "5 9 5 1 6"
                nums = result_str.strip().split()
                if len(nums) != 5:
                    continue
                try:
                    results.append({
                        "期号": issue,
                        "号码1": int(nums[0]),
                        "号码2": int(nums[1]),
                        "号码3": int(nums[2]),
                        "号码4": int(nums[3]),
                        "号码5": int(nums[4]),
                    })
                except (ValueError, IndexError):
                    continue

            print(f"[sporttery.cn] 第{page}页抓取完成 ({len(items)} 条)")

            # 检查是否还有更多页
            if total and len(results) >= total:
                break
            if len(items) < PAGE_SIZE:
                break

            page += 1
            time.sleep(0.3)  # 礼貌间隔

        except requests.RequestException as e:
            print(f"[sporttery.cn] 第{page}页网络请求失败: {e}")
            break
        except Exception as e:
            print(f"[sporttery.cn] 第{page}页解析失败: {e}")
            break

    print(f"[sporttery.cn] 共成功抓取 {len(results)} 条记录")
    return results


def deduplicate(results: list[dict]) -> list[dict]:
    """按期号去重，保留首次出现的记录"""
    seen = set()
    unique = []
    for r in results:
        key = r["期号"]
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


def save_to_csv(results: list[dict], output_path: str):
    """保存数据到 CSV 文件"""
    if not results:
        print("没有数据可保存")
        return

    # 按期号排序（降序，最新在前）
    results.sort(key=lambda x: x["期号"], reverse=True)

    ensure_data_dir()
    with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["期号", "号码1", "号码2", "号码3", "号码4", "号码5"])
        writer.writeheader()
        writer.writerows(results)

    print(f"数据已保存至: {output_path}")
    print(f"共 {len(results)} 条记录")


def fetch_all(output_path: str = DEFAULT_OUTPUT) -> list[dict]:
    """
    从体彩官方 API 抓取全部历史数据并保存。
    返回数据列表。
    """
    print("=" * 50)
    print("  排列五历史数据抓取")
    print("=" * 50)

    print("\n从体彩官方 API (sporttery.cn) 抓取...")
    all_results = fetch_from_sporttery()

    if not all_results:
        print("\n[!] 错误：无法从线上获取数据，请检查网络连接。")
        return []

    # 去重并保存
    all_results = deduplicate(all_results)
    save_to_csv(all_results, output_path)
    return all_results


def load_existing_data(csv_path: str = DEFAULT_OUTPUT) -> list[dict]:
    """加载已有的 CSV 数据"""
    if not os.path.exists(csv_path):
        return []

    results = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            results.append({
                "期号": row["期号"],
                "号码1": int(row["号码1"]),
                "号码2": int(row["号码2"]),
                "号码3": int(row["号码3"]),
                "号码4": int(row["号码4"]),
                "号码5": int(row["号码5"]),
            })
    return results


def update_data(csv_path: str = DEFAULT_OUTPUT) -> list[dict]:
    """
    更新数据：全量重新抓取（确保数据最新）。
    """
    existing = load_existing_data(csv_path)
    if existing:
        print(f"本地已有 {len(existing)} 条历史数据，将全量重新抓取以获取最新数据...")

    new_data = fetch_all(csv_path)
    return new_data


if __name__ == "__main__":
    output = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT
    update_data(output)
