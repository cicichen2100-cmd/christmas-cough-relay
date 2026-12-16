"""Schedule one visible change per occupied place in a group photo. No media I/O."""

import argparse
import json
import sys
from itertools import zip_longest


# The first detail stays visible in a crowded portrait even if the torso is hidden.
LOOKS = (
    "金铃绿尖帽、红领绿绒精灵装",
    "白球垂尖红丝绒圣诞帽、白绒翻领和袖口的正红圣诞老人大衣、金扣黑腰带",
    "短鹿角发箍、栗棕驯鹿装和格纹领巾",
    "金星头饰、墨绿分层圣诞树斗篷",
    "糖霜波浪边棕帽、彩扣姜饼装",
    "黑色小礼帽、冰蓝围巾和雪白雪人装",
    "红金礼兵帽、金肩章红礼服",
    "冬青红果花冠、酒红丝绒披肩",
    "金色大蝴蝶结头饰、紫色缎带礼盒装",
    "红白拐杖糖发带、红白斜纹外套",
    "银色雪花冠、雾蓝亮片斗篷",
    "双铃铛发箍、琥珀色金边短袄",
)


def outfit(index):
    if index < len(LOOKS):
        return LOOKS[index]
    # Vary both silhouette and colour for larger groups.
    i = index - len(LOOKS)
    colours = ("孔雀蓝", "玫红", "象牙白", "松石绿", "香槟金", "莓紫", "宝石红")
    trims = ("雪松刺绣", "雪花刺绣", "星星刺绣", "糖果刺绣", "铃铛刺绣")
    hats = ("贝雷帽", "针织帽", "绒球帽", "小礼帽", "软尖帽", "绒边发带")
    colour = colours[i % len(colours)]
    trim = trims[i % len(trims)]
    hat = hats[i % len(hats)]
    cycle = i // (len(colours)*len(trims)*len(hats))
    edging = "" if not cycle else f"{cycle}道金边"
    return f"{colour}{trim}{edging}{hat}、同色白绒领节日外套"


def relay_order(rows, lead):
    """Visit the two closest sides of each row before moving farther out."""
    row, col = lead
    axis = (col + .5) / len(rows[row])
    yield lead
    queues = []
    for r in sorted(range(len(rows)), key=lambda j: (abs(j-row), j)):
        places = [(r, c) for c in range(len(rows[r])) if (r, c) != lead]
        left = [p for p in places if (p[1]+.5) / len(rows[r]) < axis]
        right = places[len(left):]
        queues.append(list(zip_longest(reversed(left), right)))
    for layer in zip_longest(*queues):
        for pair in layer:
            if pair:
                yield from (p for p in pair if p is not None)


def beat_times(n, seconds):
    end = seconds - 2.4
    first = 2.0 if seconds < 12 else 2.4
    if n == 5 and seconds == 10:
        return [2., 3.8, 5.3, 6.6, 7.6]
    if n == 5:
        progress = [v / 7.2 for v in (0, 2.3, 4.3, 5.9, 7.2)]
    else:
        progress = [i / (n - 1) for i in range(n)]
        progress = [u + .16*u*(1-u) for u in progress]
    precision = max(2, len(str(n)))
    return [round(first + (end-first)*u, precision) for u in progress]


def plan(rows, seconds=None):
    """Rows are listed front to back, labels from viewer's left; * marks the lead."""
    if not isinstance(rows, list) or not rows or any(not isinstance(row, list) or not row for row in rows):
        raise ValueError("Use nonempty rows of labels.")
    if any(not isinstance(v, str) or not v.strip().lstrip("*").strip()
           for row in rows for v in row):
        raise ValueError("Each place needs a visible feature or position label.")
    labels = {(r, c): " ".join(v.split()) for r, row in enumerate(rows) for c, v in enumerate(row)}
    leads = [p for p, v in labels.items() if v.startswith("*")]
    if len(leads) != 1 or len(labels) < 5:
        raise ValueError("Use the lineup after filling vacant places. Mark exactly one original with *.")
    lead = leads[0]
    labels[lead] = labels[lead][1:].strip()
    n = len(labels)
    seconds = seconds if seconds is not None else (12 if n == 5 else 15)
    if not 10 <= seconds <= 15:
        raise ValueError("Duration must be 10 to 15 seconds.")
    order = list(relay_order(rows, lead))
    if len(order) != n or set(order) != set(labels) or order[0] != lead:
        raise ValueError("Incomplete lineup.")
    times = beat_times(n, seconds)
    events = []
    for i, (r, c) in enumerate(order):
        tag = f"第{r+1}排左起{c+1}·{labels[r,c]}"
        events.append(dict(row=r+1, column=c+1, who=tag, at=times[i], look=outfit(i)))
    return dict(seconds=seconds, count=n, rows=[len(row) for row in rows], events=events,
                greeting=[round(seconds-2, 2), round(seconds-.5, 2)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    try:
        data = plan(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")), args.seconds)
    except ValueError as error:
        parser.error(str(error))
    events = data["events"]
    print(f'{data["seconds"]:g}秒，前到后每排{data["rows"]}，共{data["count"]}位。每排按观众视角从左数。')
    print("每拍仅指定的一位轻咳并换装一次，换完不再动作，保留新装到片尾合声。")
    for event in events:
        print(f'{event["at"]:g}秒 {event["who"]} → {event["look"]}')
    start, stop = data["greeting"]
    print(f'各排全部换好，共{data["count"]}套不同造型，零人穿日常装。{start:g}–{stop:g}秒全员齐声说一次 Merry Christmas!')


if __name__ == "__main__":
    main()
