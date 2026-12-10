"""圖表截圖比對（視覺回歸測試）：抓出「圖有畫出來，但字型或內容錯了」的問題。

在 GitHub 雲端的 ci-ui-check.yml 裡執行：
    python tests/chart_snapshot.py

用固定的資料畫出三種圖表，和 tests/baseline/ 裡的標準答案圖逐像素比較，
差異超過門檻就失敗，並輸出 snapshot_actual_*.png（這次畫的圖）和
snapshot_diff_*.png（白色的地方就是不一樣的地方）。

注意：標準答案圖一定要在 GitHub 雲端產生。Windows 和 Ubuntu 的字型不同，
在自己電腦上畫的圖，像素本來就會不一樣。
第一次執行時還沒有標準答案圖，程式會失敗並輸出 snapshot_actual_*.png，
從 Actions 的 artifact 下載、確認畫面正確後，改名放進 tests/baseline/ 再 commit。
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageChops  # noqa: E402  Pillow 是 matplotlib 的相依套件

import expense_chart  # noqa: E402  匯入時會套用專案的中文字型設定
import expense_trend  # noqa: E402

BASELINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "baseline")

# 固定的測試資料：刻意用中文類別，才測得到中文字型
TOTALS = {"購物": 899, "餐飲": 650, "教育": 500, "娛樂": 250, "交通": 180}
MONTHLY = {"2026-09": 1200, "2026-10": 1850, "2026-11": 2479}

PIXEL_TOLERANCE = 40      # 單一像素的顏色差超過這個值，才算「不一樣」
MAX_DIFF_RATIO = 0.001    # 不一樣的像素超過 0.1%，就判定失敗

CHARTS = {
    "pie": lambda out: expense_chart.make_pie(TOTALS, out),
    "bar": lambda out: expense_chart.make_bar(TOTALS, out),
    "trend": lambda out: expense_trend.make_trend(MONTHLY, out),
}


def render(draw):
    """把圖畫在記憶體裡，回傳 Pillow 圖片。"""
    buf = io.BytesIO()
    draw(buf)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def compare(actual, expected):
    """回傳 (不一樣的像素比例, 差異圖)。圖片大小不同時，比例直接當作 100%。"""
    if actual.size != expected.size:
        return 1.0, None
    diff = ImageChops.difference(actual, expected).convert("L")
    mask = diff.point(lambda v: 255 if v > PIXEL_TOLERANCE else 0)
    changed = mask.histogram()[255]
    return changed / (actual.width * actual.height), mask


def main():
    failures = []
    for name, draw in CHARTS.items():
        image = render(draw)
        baseline_path = os.path.join(BASELINE_DIR, f"{name}.png")

        if not os.path.exists(baseline_path):
            image.save(f"snapshot_actual_{name}.png")
            failures.append(f"[{name}] 還沒有標準答案圖 tests/baseline/{name}.png，"
                            f"已輸出 snapshot_actual_{name}.png")
            continue

        ratio, mask = compare(image, Image.open(baseline_path).convert("RGB"))
        print(f"[{name}] 與標準答案圖的差異：{ratio:.4%}")
        if ratio > MAX_DIFF_RATIO:
            image.save(f"snapshot_actual_{name}.png")
            if mask is not None:
                mask.save(f"snapshot_diff_{name}.png")
            failures.append(f"[{name}] 和標準答案圖差異 {ratio:.2%}，超過 {MAX_DIFF_RATIO:.1%}")

    if failures:
        print("\n".join(failures))
        sys.exit(1)
    print("圖表截圖比對通過")


if __name__ == "__main__":
    main()
