"""从第 06 阶段接线和物料表核对灯序，计算平均电流。仅使用 Python 标准库。"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))[1:]


def check():
    nets = {(r, p): n for board, r, p, n in rows("引脚网络.csv") if board == "Board1"}
    bom = {r: (s, v) for s, _, _, v, n, refs, _ in rows("06-新增物料.csv")
           for r in refs.split()}
    keys = {k: name for k, name, *_ in rows("按键坐标.csv")}
    leds = rows("06-键灯映射.csv")
    assert len(leds) == len(keys) == 87 and {t[2] for t in leds} == set(keys)
    prev = "KB_IN"
    for i, (order, offset, k, name, ref, cap, di, do, *_) in enumerate(leds):
        assert int(order) == i+1 and int(offset) == i*3 and keys[k] == name
        assert ref == "LED"+k and cap == "C"+str(100+int(k))
        assert bom[ref][0] == "WS2812B-2020-V6" and bom[cap][1] == "100n"
        assert nets[ref, "3"] == di == prev
        assert nets.get((ref, "1"), "NC") == do == (f"PX{i+1:02d}" if i < 86 else "NC")
        assert nets[ref, "2"] == nets[cap, "2"] == "GND"
        assert nets[ref, "4"] == nets[cap, "1"] == "KB_5V"
        prev = do
    assert bom["U51"][0] == "TPS2553DBVR-1" and bom["R93"][1] == "56k"
    assert nets["U51", "5"] == nets["R93", "1"] == "KB_ILIM"
    assert nets["U51", "6"] == nets["U52", "6"] == "KB_5V"
    assert nets["U31", "4"] == nets["U50", "2"] == "KB_BOOST"
    assert nets["U31", "5"] == nets["U51", "3"] == "KB_LOAD"
    assert nets["U31", "7"] == nets["U52", "3"] == "KEY_RGB_DATA"
    assert nets["U52", "4"] == nets["R97", "1"] == "KB_TX" and nets["R97", "2"] == "KB_IN"
    for i, pin in enumerate([6, 12, 17, 18, 20, 19]):
        assert nets["U31", str(pin)] == nets[f"R{80+i}", "1"]
        assert nets["J50", str(i+1)] == nets[f"R{80+i}", "2"]
    assert nets["J50", "7"] == "GND" and nets["J50", "8"] == "UI_3V3"


def budget():
    # 支路电流为 5 V 侧总额度，含各自外围。未计充电、Hub 和静态损耗。
    # 917 mA 是第 05 阶段 ILIM 档的下界，只能作为有线输入的校核线，
    # 不能当作整机的持续供电额度。低电量和无线工况要看独立的上游预算。
    cases = [("屏幕与副控", 800, 0, 0), ("键灯首测", 800, 0, 50),
             ("双灯各50", 800, 50, 50), ("减载后双灯", 500, 50, 100),
             ("键灯限流上界加外围估值", 800, 50, 530)]
    with (ROOT / "06-供电预算.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["假设工况", "3V3总计_mA", "前灯_mA", "键灯_mA", "SYS_RAW_V",
                    "假设效率", "SYS_RAW需求_mA", "相对917mA余量_mA_仅有线",
                    "状态", "限制说明"])
        for tag, core, front, keys in cases:
            for raw, eff in [(4.3, .80), (3.7, .85), (3.0, .80)]:
                current = (3.3*core + 5*(front+keys))/(raw*eff)
                margin = 917-current
                if raw <= 3.0:
                    state = "禁止"
                    note = "低电量下先关闭键灯、前灯和副控"
                elif current > 917:
                    state = "超限"
                    note = "超过有线输入校核线"
                elif margin < 25:
                    state = "仅试制"
                    note = "余量不足，需限流电源和电子负载"
                else:
                    state = "候选"
                    note = "仍需实测启动浪涌、压降和温升"
                w.writerow([tag, core, front, keys, raw, eff, round(current, 1),
                            round(margin, 1) if raw == 4.3 else "", state, note])


if __name__ == "__main__":
    check()
    budget()
    print("87 键灯序与 TFT 接线核对通过，已生成 06-供电预算.csv")

