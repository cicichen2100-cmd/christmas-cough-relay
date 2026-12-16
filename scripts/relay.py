"""Schedule one visible change per occupied place in a group photo. No media I/O."""

import argparse
import json
import sys
from itertools import zip_longest


# One open-face garment per place. The order matches assets/wardrobe.jpg.
LOOKS = (
    "精灵·金铃弯绿帽、红锯齿领袖、翡翠绿绒衣金扣黑腰带、红白条纹裤",
    "圣诞老人·白球垂尖红帽、酒红丝绒大衣、厚白绒领和门襟袖口、金扣宽黑皮带",
    "驯鹿·露脸鹿耳帽配枝角和帽顶红鼻、栗棕短绒连体衣、奶油色椭圆胸腹",
    "圣诞树·金星尖帽、松绿缎带圈层层叠成锥形树裙、红蓝金小球",
    "姜饼·斜戴迷你红帽、焦糖绒连体衣、白糖霜波浪滚边、红领结和彩扣",
    "红绒圣诞披风·侧垂白球红帽、白绒圆肩、古金花扣和红手套",
    "冬青精灵·红尖帽配金铃、松绿短斗篷、红果绣领和条纹袖",
    "浅棕幼鹿·奶油鹿耳短角帽、米杏羊羔绒连体衣、酒红丝绒领结",
    "霜雪松树·银星绿帽、覆雪松针层叠绒披肩、金色小铃铛",
    "糖霜饼干·白色波纹软帽、肉桂绒短外套、松绿蝴蝶结和白色盘扣",
)


def outfit(index):
    if index < len(LOOKS):
        return LOOKS[index]
    # Vary trim and headwear within the same five costume families.
    i = index - len(LOOKS)
    motifs = ("金线冬青", "银线雪花", "金色星星", "红白糖杖", "红果", "小铜铃")
    accents = ("天鹅绒结", "刺绣", "缎带", "胸针", "织锦", "串珠", "滚边")
    motif = motifs[(i // 5) % len(motifs)]
    trim = accents[(i // (5 * len(motifs))) % len(accents)]
    cycle = i // (5 * len(motifs) * len(accents))
    base = ("绿绒精灵帽和尖领短衣", "圣诞老人红帽和白毛边红绒长袍",
            "短鹿角露耳帽和焦糖鹿绒衣", "树顶星帽和叠层绿缎裙",
            "姜饼软帽和奶油波纹连体衣")[i % 5]
    return f"{base}，帽沿与领口配{str(cycle + 1) + '排' if cycle else ''}{motif}{trim}"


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


def default_seconds(n):
    return 10 if n <= 10 else 12 if n <= 15 else 15


def rhythm(n, seconds):
    """Return (time, wave) pairs. Zero denotes an isolated solo beat."""
    # Make room for the entrance, then start quickly regardless of output length.
    if n == 5:
        return [(1.15, 0), (2.75, 0), (3.95, 1), (4.25, 1), (5.25, 2)]

    beats = [(1.1, 0), (2.65, 0)]
    # Bunch the remaining changes into short overlapping bursts. Put the
    # larger bursts last. Allow the last change to settle before checking gaps.
    remaining = n - len(beats)
    start = 3.8
    available = seconds - 3.2 - start
    waves = min(remaining // 2, int(available / 1.05) + 1)
    width, extra = divmod(remaining, waves)
    burst = []
    offset = 0.
    for wave in range(1, waves + 1):
        size = width + int(wave > waves - extra)
        # Within a burst, the next intake starts during the previous recovery.
        length = (.55 if wave % 2 else .65) if size >= 3 else (.32 if wave % 2 else .40)
        if wave > 1:
            offset += .98 if wave % 2 == 0 else .88
        for j in range(size):
            u = j / (size - 1)
            burst.append((offset + length * (u + .18*u*(1-u)), wave))
        offset += length
    scale = min(1., available / offset)
    precision = max(2, len(str(n)))
    return beats + [(round(start + dt * scale, precision), wave) for dt, wave in burst]


def beat_times(n, seconds):
    return [time for time, _ in rhythm(n, seconds)]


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
    seconds = seconds if seconds is not None else default_seconds(n)
    if not 10 <= seconds <= 15:
        raise ValueError("Duration must be 10 to 15 seconds.")
    order = list(relay_order(rows, lead))
    if len(order) != n or set(order) != set(labels) or order[0] != lead:
        raise ValueError("Incomplete lineup.")
    beats = rhythm(n, seconds)
    events, assigned = [], set()
    for i, ((r, c), (at, wave)) in enumerate(zip(order, beats)):
        key = (r+1, c+1)
        if key in assigned:
            raise ValueError("Already scheduled this position.")
        assigned.add(key)
        tag = f"第{r+1}排左起{c+1}·{labels[r,c]}"
        events.append(dict(row=r+1, column=c+1, who=tag, at=at, wave=wave, look=outfit(i)))
    if len(assigned) != n:
        raise ValueError("A position was skipped.")
    return dict(seconds=seconds, count=n, rows=[len(row) for row in rows], events=events,
                finish=[round(seconds-3.0, 2), round(seconds-2.4, 2)],
                greeting=[round(seconds-2, 2), round(seconds-.5, 2)])


def cue_sheet(data):
    """Group instructions by action, without assigning a second outfit to anyone."""
    lines = [f'{data["seconds"]:g}秒，前到后每排{data["rows"]}，共{data["count"]}位。按观众视角从左数。',
             '每个位置仅轻咳换装一次，换好即退出接力，保留衣帽到最后。']
    current = None
    for e in data["events"]:
        if e["wave"] != current:
            current = e["wave"]
            if not current:
                lines.append("前两位分别独咳，前一位换完再轮到下一位")
            else:
                size = sum(other["wave"] == current for other in data["events"])
                lines.append(f"第{current}拨，{size}位接近同时变，咳声错开、动作交叠" if size > 1 else "停一拍，最后一位接上")
        lines.append(f'{e["at"]}秒 {e["who"]} → {e["look"]}')
    a, b = data["finish"]
    start, stop = data["greeting"]
    lines.append(f'{a:g}–{b:g}秒仅补仍穿原装的位置。已穿圣诞装者绝不再变。全换好则只相视一笑。')
    lines.append(f'全员{data["count"]}套造型保持不变，{start:g}–{stop:g}秒齐声说一次 Merry Christmas!')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    try:
        data = plan(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")), args.seconds)
    except ValueError as error:
        parser.error(str(error))
    print(cue_sheet(data))


if __name__ == "__main__":
    main()
