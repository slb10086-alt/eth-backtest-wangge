import streamlit as st
import pandas as pd
import matplotlib
matplotlib.use('Agg') # 必须在导入backtrader前
import backtrader as bt
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, date
import io

# 页面配置
st.set_page_config(page_title="ETH网格回测云端版", layout="wide")
st.title("🚀 ETH 网格高级回测系统 (云端版)")

# --- 侧边栏 ---
with st.sidebar:
    st.header("第1步：上传数据")
    uploaded_file = st.file_uploader("请上传以太坊K线CSV文件", type=['csv'])
    st.info("提示：请从Binance Vision下载CSV格式数据")
    
    st.header("第2步：策略设置")
    s_date = st.date_input("开始日期", date(2022, 1, 1))
    e_date = st.date_input("结束日期", date.today())
    act_px = st.number_input("激活价格", value=2000.0)
    
    st.markdown("---")
    cash = st.number_input("初始资金(USDT)", value=10000.0)
    lev = st.slider("杠杆倍数", 1.0, 20.0, 5.0)
    
    st.markdown("---")
    up = st.number_input("网格上限", value=4000.0)
    lo = st.number_input("网格下限", value=1500.0)
    gn = st.slider("网格数量", 10, 200, 50)
    sz = st.number_input("每格数量(ETH)", value=0.1)
    
    run_btn = st.button("🔥 开始回测", use_container_width=True)

# --- 策略定义 ---
class BinancePandasData(bt.feeds.PandasData):
    params = (('datetime', None), ('open', 'open'), ('high', 'high'), 
              ('low', 'low'), ('close', 'close'), ('volume', 'volume'))

class GridStrategy(bt.Strategy):
    params = dict(upper=0, lower=0, n_grid=0, size=0, leverage=1.0, start_price=0.0)
    def __init__(self):
        self.grid_spacing = (self.p.upper - self.p.lower) / self.p.n_grid
        self.levels = [self.p.lower + i * self.grid_spacing for i in range(self.p.n_grid + 1)]
        self.grid_status = {level: False for level in self.levels}
        self.activated, self.liquidated = False, False
        self.value_history, self.time_history, self.margin_history, self.price_history = [], [], [], []

    def next(self):
        equity = self.broker.getvalue()
        if equity <= 0:
            self.liquidated = True
            self.env.runstop()
            return
        if not self.activated:
            if self.data.low[0] <= self.p.start_price <= self.data.high[0]: self.activated = True
            else: return
        self.value_history.append(equity)
        self.time_history.append(self.data.datetime.datetime(0))
        self.price_history.append(self.data.close[0])
        margin = abs(self.getposition().size * self.data.close[0]) / self.p.leverage
        self.margin_history.append(margin)
        for level in self.levels:
            if self.data.low[0] < level and not self.grid_status[level]:
                if (self.broker.get_cash() * self.p.leverage) > level * self.p.size:
                    self.buy(size=self.p.size, price=level); self.grid_status[level] = True
            elif self.data.high[0] > (level + self.grid_spacing) and self.grid_status[level]:
                self.sell(size=self.p.size, price=level + self.grid_spacing); self.grid_status[level] = False

# --- 运行逻辑 ---
if run_btn:
    if uploaded_file is None:
        st.error("请先上传CSV数据文件！")
    else:
        try:
            # 读取上传的文件
            df = pd.read_csv(uploaded_file)
            df.columns = [c.strip().lower() for c in df.columns]
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df.set_index('timestamp', inplace=True)
            mask = (df.index >= pd.Timestamp(s_date)) & (df.index <= pd.Timestamp(e_date))
            df_filtered = df.loc[mask]

            if df_filtered.empty:
                st.warning("所选时间段无数据")
            else:
                cerebro = bt.Cerebro()
                cerebro.adddata(BinancePandasData(dataname=df_filtered))
                cerebro.addstrategy(GridStrategy, upper=up, lower=lo, n_grid=gn, size=sz, leverage=lev, start_price=act_px)
                cerebro.broker.setcash(cash)
                cerebro.broker.setcommission(commission=0.0004, leverage=lev)
                
                with st.spinner("回测计算中..."):
                    strat = cerebro.run()[0]
                
                if strat.liquidated: st.error("🚨 账户已爆仓！")
                elif not strat.activated: st.warning("⚠️ 未触及激活价格")
                else:
                    st.success("回测完成")
                    val = cerebro.broker.getvalue()
                    col1, col2 = st.columns(2)
                    col1.metric("最终净值", f"{val:.2f} USDT")
                    col2.metric("累计盈亏", f"{val-cash:.2f} USDT", delta=f"{((val-cash)/cash)*100:.2f}%")

                    fig = make_subplots(specs=[[{"secondary_y": True}]])
                    fig.add_trace(go.Scatter(x=strat.time_history, y=strat.value_history, name="净值", line=dict(color='cyan')), secondary_y=False)
                    fig.add_trace(go.Scatter(x=strat.time_history, y=strat.margin_history, name="保证金", fill='tozeroy', line=dict(color='rgba(255,0,0,0.2)')), secondary_y=False)
                    fig.add_trace(go.Scatter(x=strat.time_history, y=strat.price_history, name="ETH价格(右轴)", line=dict(color='orange', dash='dot')), secondary_y=True)
                    fig.update_layout(template="plotly_dark", height=600, hovermode='x unified')
                    st.plotly_chart(fig, use_container_width=True)
        except Exception as e:
            st.error(f"出错啦: {e}")
else:
    st.info("👈 请在左侧上传CSV并设置参数，然后点开始。")