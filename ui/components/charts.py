"""Plotly 图表组件"""
from __future__ import annotations

from typing import Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def candlestick_chart(
    df: pd.DataFrame,
    title: str = "K线图",
    show_volume: bool = True,
    show_ma: bool = True,
    show_bb: bool = False,
    show_macd: bool = True,
    height: int = 700,
) -> go.Figure:
    """
    绘制蜡烛图（含指标叠加）

    Args:
        df: 包含 date/open/high/low/close/volume 的 DataFrame
        title: 图表标题
        show_volume: 显示成交量
        show_ma: 显示均线
        show_bb: 显示布林带
        show_macd: 显示 MACD 指标
    """
    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text="暂无数据", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)
        return fig

    rows = 1 + (1 if show_volume else 0) + (1 if show_macd else 0)
    row_heights = [0.6] + [0.2] * (rows - 1)

    specs = [[{"type": "candlestick"}]]
    if show_volume:
        specs.append([{"type": "bar"}])
    if show_macd:
        specs.append([{"type": "scatter"}])

    fig = make_subplots(
        rows=rows,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=row_heights,
        specs=specs,
    )

    # K线
    fig.add_trace(
        go.Candlestick(
            x=df["date"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name="K线",
            increasing_line_color="#ef5350",
            decreasing_line_color="#26a69a",
        ),
        row=1, col=1,
    )

    # 均线
    if show_ma:
        ma_configs = [
            ("ma5", "#FFA726", "MA5"),
            ("ma20", "#AB47BC", "MA20"),
            ("ma60", "#42A5F5", "MA60"),
        ]
        for col_name, color, label in ma_configs:
            if col_name in df.columns:
                fig.add_trace(
                    go.Scatter(
                        x=df["date"], y=df[col_name],
                        name=label, line=dict(color=color, width=1),
                        opacity=0.8,
                    ),
                    row=1, col=1,
                )

    # 布林带
    if show_bb and "bb_upper" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["bb_upper"],
                name="布林上轨", line=dict(color="#78909C", width=1, dash="dash"),
                opacity=0.6,
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["bb_lower"],
                name="布林下轨", line=dict(color="#78909C", width=1, dash="dash"),
                fill="tonexty", fillcolor="rgba(120,144,156,0.1)",
                opacity=0.6,
            ),
            row=1, col=1,
        )

    current_row = 2

    # 成交量
    if show_volume and "volume" in df.columns:
        colors = ["#ef5350" if c >= o else "#26a69a"
                  for c, o in zip(df["close"], df["open"])]
        fig.add_trace(
            go.Bar(
                x=df["date"], y=df["volume"],
                name="成交量", marker_color=colors, opacity=0.7,
            ),
            row=current_row, col=1,
        )
        current_row += 1

    # MACD
    if show_macd and "macd" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["macd"],
                name="MACD", line=dict(color="#1976D2", width=1.5),
            ),
            row=current_row, col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df["date"], y=df["macd_signal"],
                name="Signal", line=dict(color="#E53935", width=1.5),
            ),
            row=current_row, col=1,
        )
        if "macd_hist" in df.columns:
            hist_colors = ["#ef5350" if v >= 0 else "#26a69a" for v in df["macd_hist"]]
            fig.add_trace(
                go.Bar(
                    x=df["date"], y=df["macd_hist"],
                    name="MACD柱", marker_color=hist_colors, opacity=0.6,
                ),
                row=current_row, col=1,
            )

    fig.update_layout(
        title=title,
        height=height,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        template="plotly_dark",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=50, r=50, t=60, b=20),
    )
    fig.update_xaxes(showgrid=True, gridcolor="rgba(255,255,255,0.1)")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(255,255,255,0.1)")

    return fig


def equity_curve_chart(
    data: list[dict] | pd.Series,
    title: str = "资产曲线",
    benchmark: Optional[pd.Series] = None,
    height: int = 400,
) -> go.Figure:
    """绘制资产曲线"""
    fig = go.Figure()

    if isinstance(data, list) and data:
        dates = [d["date"] for d in data]
        values = [d["value"] for d in data]
    elif isinstance(data, pd.Series) and not data.empty:
        dates = data.index.tolist()
        values = data.values.tolist()
    else:
        fig.add_annotation(text="暂无数据", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)
        return fig

    fig.add_trace(go.Scatter(
        x=dates, y=values,
        name="资产价值",
        line=dict(color="#42A5F5", width=2),
        fill="tozeroy", fillcolor="rgba(66,165,245,0.1)",
    ))

    if benchmark is not None and not benchmark.empty:
        fig.add_trace(go.Scatter(
            x=benchmark.index, y=benchmark.values,
            name="基准",
            line=dict(color="#78909C", width=1.5, dash="dash"),
        ))

    fig.update_layout(
        title=title,
        height=height,
        template="plotly_dark",
        showlegend=True,
        xaxis_title="日期",
        yaxis_title="资产价值（元）",
        margin=dict(l=50, r=20, t=50, b=30),
    )
    return fig


def portfolio_pie_chart(positions: dict, cash: float, height: int = 350) -> go.Figure:
    """绘制持仓分布饼图"""
    labels = ["现金"] + list(positions.keys())
    values = [cash] + [pos.market_value for pos in positions.values()]

    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.4,
        textinfo="label+percent",
        textposition="outside",
    ))
    fig.update_layout(
        title="持仓分布",
        height=height,
        template="plotly_dark",
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return fig


def rsi_chart(df: pd.DataFrame, height: int = 200) -> go.Figure:
    """绘制 RSI 指标图"""
    fig = go.Figure()

    rsi_col = "rsi14"
    if rsi_col not in df.columns:
        return fig

    fig.add_trace(go.Scatter(
        x=df["date"], y=df[rsi_col],
        name="RSI(14)",
        line=dict(color="#FFA726", width=2),
    ))

    # 超买/超卖线
    fig.add_hline(y=70, line_color="#ef5350", line_dash="dash", opacity=0.7)
    fig.add_hline(y=30, line_color="#26a69a", line_dash="dash", opacity=0.7)
    fig.add_hrect(y0=30, y1=70, fillcolor="rgba(255,255,255,0.05)", line_width=0)

    fig.update_layout(
        title="RSI(14)",
        height=height,
        template="plotly_dark",
        showlegend=False,
        yaxis=dict(range=[0, 100]),
        margin=dict(l=50, r=20, t=40, b=20),
    )
    return fig


def drawdown_chart(equity_curve: list[dict] | pd.Series, height: int = 250) -> go.Figure:
    """绘制回撤曲线"""
    fig = go.Figure()

    if isinstance(equity_curve, list) and equity_curve:
        values = pd.Series([d["value"] for d in equity_curve])
    elif isinstance(equity_curve, pd.Series):
        values = equity_curve
    else:
        return fig

    cummax = values.expanding().max()
    drawdown = (values - cummax) / cummax * 100

    dates = [d["date"] for d in equity_curve] if isinstance(equity_curve, list) else range(len(values))

    fig.add_trace(go.Scatter(
        x=dates, y=drawdown,
        name="回撤",
        fill="tozeroy",
        fillcolor="rgba(239,83,80,0.3)",
        line=dict(color="#ef5350", width=1),
    ))

    fig.update_layout(
        title="回撤曲线",
        height=height,
        template="plotly_dark",
        showlegend=False,
        yaxis_title="回撤(%)",
        margin=dict(l=50, r=20, t=40, b=20),
    )
    return fig
