"""AJ87 主电源平均模型。Python 3 运行，绘图另需 matplotlib。"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# TPS2553-1 数据手册公式 1–3，R70 单位 kΩ，考虑 1% 公差。
R70 = 150
I_MIN = 25230/(R70*1.01)**1.016
I_TYP = 23950/R70**.977
I_MAX = 22980/(R70*.99)**.94
# 第三列为升压器输出总电流。限流时给开关上游泄放、上拉及自耗留 2 mA。
# 旧版两组仅作对照。限流和锁断是分开的静态边界，不模拟芯片瞬时响应。
LOADS = [('仅输入', 80, 0), ('输入和前灯', 150, 100),
         ('副控与前灯首测', 800, 50), ('副控与前灯', 800, 100),
         ('限流典型估算', 800, round(I_TYP+2, 2)),
         ('限流上界估算', 800, round(I_MAX+2, 2)),
         ('锁断后升压仍开', 800, 2),
         ('原版对照250', 800, 250), ('原版对照500', 800, 500)]
# 供电方式、输入限流 A、是否允许快充
MODES = [('无线', 0., False), ('USB100', .095, False),
         ('USB500', .475, True), ('ILIM', 1610/1620, True)]
FAST = 890/1000  # R51，典型 A
C = 40e-6        # C45、C47、C48、C53
# 开路电压 V、包及线束电阻 Ω、BAT-OUT 等效电阻 Ω、两路效率
TYP = (3.7, .080, .050, .85)
LOW = (3.2, .100, .100, .80)


def check_board():
    with (ROOT/'引脚网络.csv').open(encoding='utf-8-sig') as f:
        nets = {(r,p):n for b,r,p,n in csv.reader(f) if b=='Board1'}
    with (ROOT/'05-新增物料.csv').open(encoding='utf-8-sig') as f:
        bom = {r:row[3] for row in csv.reader(f) for r in row[5].split()}
    with (ROOT/'05-新增物料.csv').open(encoding='utf-8-sig') as f:
        assert any(row[0]=='TPS2553DBVR-1' and row[5]=='U44' for row in csv.reader(f))
    assert bom['R70']==f'{R70}k' and 100<I_MIN<I_TYP<I_MAX<250
    expected = {
        'U44':'LED_PRE GND FRONT_PWR_EN LED_FLT_N LED_ILIM LED_5V',
        'R70':'LED_ILIM GND', 'R71':'LED_PRE LED_FLT_N', 'R72':'LED_5V GND',
        'C59':'LED_PRE GND', 'C60':'LED_5V GND'}
    for ref,labels in expected.items():
        for pin,n in enumerate(labels.split(),1):
            assert nets[ref,str(pin)]==n
    for ref,pin in [('U42','6'),('C54','1'),('C55','1'),('R65','1'),('C58','1'),('R67','1')]:
        assert nets[ref,pin]=='LED_PRE'
    assert nets['U43','6']==nets['J42','1']=='LED_5V'
    for ref in ['C45','C47','C48','C53']:
        assert bom[ref]=='10u' and {nets[ref,'1'],nets[ref,'2']}=={'SYS_RAW','GND'}
    for ref,val,net in [('R51','1k','ISET'),('R52','1k62','ILIM')]:
        assert bom[ref]==val and nets[ref,'1']==net and nets[ref,'2']=='GND'


def simulate(mode, load, pack=TYP, cap=C, dt=0.2e-6, pulse=False):
    """一般工况维持 6 ms。脉冲工况在 1–5 ms 施加负载，之后回到仅输入。"""
    _,limit,enabled = mode
    voc,rpack,rfet,eff = pack
    v = 4.4 if limit else voc
    above = longest = 0.
    trace = []
    count = round((.009 if pulse else .006)/dt)
    for k in range(count):
        t = k*dt
        _,i33,i5 = LOADS[0] if pulse and not .001 <= t < .005 else load
        il = (3.3*i33 + 5*i5)/1000/eff/v
        # Ibat 正为放电。忽略开关纹波和补电比较器迟滞。
        dis = max(0., (voc-v)/(rpack+rfet))
        # 以 4.3 V 为理想 DPPM 钳位点。电容跌到该点前维持快充，
        # 限流时先降充电，电池供电期间充电为零。
        chg = min(FAST, max(0., limit-il + (v-4.3)*cap/dt)) if enabled and v>=4.3 else 0.
        ib = dis-chg
        source = min(limit, max(0., il-ib + (4.4-v)*cap/dt))
        dv = (source + ib - il)*dt/cap
        above = above+dt if dis*rfet>=.200 else 0.
        longest = max(longest,above)
        if pulse and k % max(1,round(2e-6/dt))==0:
            trace.append((t*1000,source,ib,il,v))
        v += dv
        if v<2.5:
            raise ValueError('SYS_RAW 超出本模型适用范围')
    assert abs(source+ib-il)<1e-6 and source<=limit+1e-9
    return (source,ib,il,v,dis*rfet,longest),trace


def hold_time(load,limit,cap=C,dt=0.1e-6):
    """无电池、禁充，理想恒功率阶跃使 SYS_RAW 从 4.4 V 下降至 3.0 V。"""
    _,a,b = load
    power = (3.3*a+5*b)/1000/TYP[3]
    if power/4.4<=limit:
        return None
    v,t = 4.4,0.
    while v>3.:
        v += (limit-power/v)*dt/cap
        t += dt
    return t*1e6


def plot(trace):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    font = next((n for n in ('Microsoft YaHei','PingFang SC','Noto Sans CJK SC','SimHei')
                 if n in {f.name for f in font_manager.fontManager.ttflist}), 'sans-serif')
    plt.rcParams.update({'font.family':font,'axes.unicode_minus':False,'font.size':11})
    t,src,ib,il,v = zip(*trace)
    fig,(a,b) = plt.subplots(2,1,figsize=(11,6.3),sharex=True,height_ratios=[2.1,1])
    fig.subplots_adjust(left=.09,right=.96,top=.78,bottom=.18,hspace=.14)
    ink='#17314a'
    fig.text(.09,.92,'AJ87   |   前灯处于限流上界时，电池仍需补电',fontsize=19,color=ink,weight='bold')
    fig.text(.09,.86,'5 V 有线输入     /     ILIM 典型 994 mA     /     电池开路 3.7 V     /     两路效率 85%',color='#536378')
    for ax in (a,b):
        ax.axvspan(1,5,color='#fff3dd')
        ax.grid(axis='y',color='#dae1e6',lw=.7)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0,pad=7,colors=ink)
        ax.set_xlim(0,9)
    a.axhline(0,color='#8291a0',lw=1)
    a.plot(t,il,color=ink,label='系统取电',lw=2)
    a.plot(t,src,color='#137f83',label='有线输入',lw=2,ls='--')
    a.plot(t,ib,color='#cc532c',label='电池电流',lw=2.6)
    a.set_ylim(-1.12,1.65)
    a.set_ylabel('电流 (A)')
    a.legend(loc='lower right',bbox_to_anchor=(1,.99),ncol=3,frameon=False,fontsize=10)
    a.text(3,.50,f'电池补电 {max(ib)*1000:.0f} mA',ha='center',color='#a84019')
    a.text(6.95,-.65,'恢复充电 890 mA',ha='center',color='#a84019')
    b.plot(t,v,color='#405ca8',lw=2.2)
    b.set_ylim(3.45,4.55)
    b.set_yticks([3.6,4,4.4])
    b.text(3,3.92,f'SYS_RAW 约 {min(v):.2f} V',ha='center',color='#405ca8')
    b.set_ylabel('电压 (V)')
    b.set_xlabel('时间 (ms)')
    fig.text(.09,.036,'黄色区间为 3.3 V / 800 mA 和 5 V / 211 mA 限流上界估算。电池电流为正表示放电。曲线来自平均模型，未计芯片环路延迟。',fontsize=10,color='#536378')
    fig.savefig(ROOT/'AJ87-05-current.png',dpi=160)
    plt.close(fig)


if __name__=='__main__':
    check_board()
    print('U44 min / typ / max (mA):', *(round(i,2) for i in (I_MIN,I_TYP,I_MAX)))
    with (ROOT/'05-电流仿真.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['参数组','供电','负载','3.3V_mA','升压总输出_mA','输入_mA','电池_mA(正放负充)',
                      'SYS_RAW负载_mA','SYS_RAW_V','放电路径压降_mV','持续超过200mV达250us'])
        for label,pack in [('典型假设',TYP),('低电压假设',LOW)]:
            for mode in MODES:
                for load in LOADS:
                    (src,ib,il,v,drop,duration),_=simulate(mode,load,pack)
                    out.writerow([label,mode[0],*load,round(src*1000),round(ib*1000),
                                  round(il*1000),round(v,3),round(drop*1000,1),
                                  '有风险，未模拟关断' if duration>=250e-6 else '否'])
    for _,limit,_ in MODES[1:]:
        print(f'{limit*1000:.0f} mA, no battery, us to 3 V:',
              [round(h,1) if (h:=hold_time(load,limit)) else '-' for load in LOADS])
    low_limit = ('ILIM 下限', 1500/(1620*1.01), True)
    for led in (50,100,I_MAX+2):
        result,_ = simulate(low_limit,('副控',800,led),LOW)
        print(f'ILIM min, 800 mA + LED {led} mA, battery {result[1]*1000:+.1f} mA')
    _,trace=simulate(MODES[3],LOADS[5],pulse=True)
    print('peak A, min V:',max(p[2] for p in trace),min(p[4] for p in trace))
    try:
        plot(trace)
    except ImportError:
        print('CSV 已生成，重画波形需要 matplotlib')
