"""用 Olist 的 Kaggle 原始 ZIP 复算差评率异动、分解和商家排查顺序。"""
import argparse
import sqlite3
from contextlib import closing
from itertools import permutations
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
WEEKS = pd.date_range("2018-01-01", "2018-07-23", freq="W-MON")
WEEK = pd.Timedelta(weeks=1)
MIN_WEEKLY_ORDERS = 500
MIN_SELLER_ORDERS = 10
COLUMNS = {
    "orders": [
        "order_id", "customer_id", "order_status", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ],
    "order_items": ["order_id", "product_id", "seller_id", "shipping_limit_date"],
    "products": ["product_id", "product_category_name"],
    "order_reviews": ["order_id", "review_id", "review_score", "review_answer_timestamp"],
    "customers": ["customer_id", "customer_state"],
}


def load_orders(archive):
    """只读分析所需字段，SQL 返回有评分和无评分的已送达订单。"""
    with ZipFile(archive) as data, closing(sqlite3.connect(":memory:")) as conn:
        members = {Path(name).name: name for name in data.namelist()}
        for table, columns in COLUMNS.items():
            name = f"olist_{table}_dataset.csv"
            if name not in members:
                raise ValueError(f"压缩包缺少文件 {name}")
            with data.open(members[name]) as source:
                frame = pd.read_csv(source, usecols=columns)
            if table == "orders":
                print(f"原始订单 {len(frame):,}")
            frame.to_sql(table, conn, index=False)
        sql = (HERE / "orders.sql").read_text(encoding="utf-8")
        base = pd.read_sql_query(sql, conn, parse_dates=["week_start"])

    if not base.order_id.is_unique:
        raise ValueError("关联后订单重复，请复核订单粒度")
    single = base.loc[base.seller_count == 1].copy()
    rated = single.dropna(subset=["score"]).copy()
    print(f"有效送达 {len(base):,} → 单商家 {len(single):,} → 有评分 {len(rated):,}")
    rated["bad"] = rated.score <= 2
    rated["late_bad"] = rated.bad & rated.late.eq(1)
    rated["early_bad"] = rated.bad & rated.before_delivery.eq(1)
    rated["overdue_open_low"] = rated.early_bad & rated.after_due.eq(1)
    return single.groupby("week_start").size(), rated


def find_spike(delivered, rated):
    """在固定日历上比较相邻周，样本不足时跳过该周涉及的两次比较。"""
    trend = rated.groupby("week_start").agg(
        rated=("order_id", "size"), low=("bad", "sum"), delayed=("late", "sum"),
        delayed_low=("late_bad", "sum"), pre_delivery_low=("early_bad", "sum"),
        overdue_open_low=("overdue_open_low", "sum"),
    ).reindex(WEEKS)
    trend.index.name = "week_start"
    trend["delivered"] = delivered.reindex(WEEKS)
    trend["coverage_pct"] = 100 * trend.rated / trend.delivered
    trend["low_pct"] = 100 * trend.low / trend.rated
    trend["delay_pct"] = 100 * trend.delayed / trend.rated
    eligible = trend.rated >= MIN_WEEKLY_ORDERS
    trend["change_pp"] = trend.low_pct.where(eligible).diff()
    if not trend.change_pp.gt(0).any():
        raise ValueError("没有符合样本门槛且差评率环比上升的周")
    target = trend.change_pp.idxmax()
    print(f"窗口内有评分订单 {trend.rated.sum():,}，可比周对 {trend.change_pp.count()}")
    print(trend.loc[target - WEEK:target].round(4).to_string())
    # 压力测试。给上周所有无评分订单记差评，给本周所有无评分订单记好评。
    prior, current = trend.loc[target - WEEK], trend.loc[target]
    upper_prior = (prior.low + prior.delivered - prior.rated) / prior.delivered
    lower_current = current.low / current.delivered
    print(f"无评分订单极端情形下的涨幅下界 {(lower_current - upper_prior) * 100:.2f} 个百分点")
    return trend, target


def by_category(frame):
    """每个品类的订单份额、延迟率及两种交付状态下的差评率。"""
    groups = frame.groupby("segment")
    values = groups.agg(n=("bad", "size"), low=("bad", "sum"), delayed=("late", "sum"))
    cells = frame.groupby(["segment", "late"]).bad.mean().unstack().reindex(columns=[0, 1])
    values["share"] = values.n / len(frame)
    values["delay"] = values.delayed / values.n
    values[["on_rate", "late_rate"]] = cells
    if values.isna().any().any():
        raise ValueError("某品类缺少准时或延迟订单，请合并稀疏品类后重算")
    return values


def decompose(previous, current):
    """对三组因素的六种替换顺序取平均，返回各品类贡献，单位为百分点。"""
    base, now = by_category(previous), by_category(current)
    if not base.index.equals(now.index):
        raise ValueError("两周品类分组不匹配")
    factors = ["mix_pp", "delay_pp", "within_pp"]

    def contribution(inputs):
        share = inputs["mix_pp"].share
        delay = inputs["delay_pp"].delay
        rates = inputs["within_pp"]
        return 100 * share * ((1 - delay) * rates.on_rate + delay * rates.late_rate)

    parts = pd.DataFrame(0.0, index=base.index, columns=factors)
    paths = list(permutations(factors))
    for order in paths:
        inputs = dict.fromkeys(factors, base)
        before = contribution(inputs)
        for factor in order:
            inputs[factor] = now
            after = contribution(inputs)
            parts[factor] += (after - before) / len(paths)
            before = after

    parts["total_pp"] = parts.sum(axis=1)
    actual = 100 * (now.low / len(current) - base.low / len(previous))
    np.testing.assert_allclose(parts.total_pp, actual, atol=1e-10)
    np.testing.assert_allclose(parts.total_pp.sum(), 100 * (current.bad.mean() - previous.bad.mean()))
    print("\n各因素贡献（百分点）\n", parts.sum().round(5).to_string())
    detail = base.add_prefix("prev_").join(now.add_prefix("curr_")).join(parts)
    return detail.sort_values("total_pp", ascending=False)


def peer_expectation(frame, dimensions):
    """逐单计算同周同组其他商家的差评率，剔除本商家的全部订单。"""
    group = frame.groupby(dimensions).bad
    own = frame.groupby(["seller", *dimensions]).bad
    peer_n = group.transform("size") - own.transform("size")
    if peer_n.le(0).any():
        raise ValueError("分组内没有其他商家可作参照")
    return (group.transform("sum") - own.transform("sum")) / peer_n


def next_check(row):
    if row.late_low <= row.low / 2:
        return "核查准时差评的商品、描述和售后"
    if row.late_handoff_delayed > row.delayed / 2:
        return "核查备货及交运记录"
    return "核查交运后物流及预计送达时间"


def rank_sellers(current):
    work = current.copy()
    work["expected"] = peer_expectation(work, ["segment"])
    work["matched"] = peer_expectation(work, ["segment", "late"])
    if work.handoff_late.isna().any():
        raise ValueError("存在交运时间缺失的订单，需单独核查")
    work["handoff_late"] = work.handoff_late.astype(int)
    work["both_late"] = work.late.eq(1) & work.handoff_late.eq(1)
    sellers = work.groupby("seller").agg(
        rated=("bad", "size"), low=("bad", "sum"), delayed=("late", "sum"),
        late_low=("late_bad", "sum"), late_handoff=("handoff_late", "sum"),
        late_handoff_delayed=("both_late", "sum"),
        expected=("expected", "sum"), matched_expected=("matched", "sum"),
    )
    sellers["on_time_low"] = sellers.low - sellers.late_low
    sellers["low_pct"] = 100 * sellers.low / sellers.rated
    sellers["excess"] = sellers.low - sellers.expected
    sellers["matched_excess"] = sellers.low - sellers.matched_expected
    eligible = sellers[sellers.rated >= MIN_SELLER_ORDERS]
    queue = eligible[eligible.excess > 0].reset_index().sort_values(
        ["excess", "rated", "seller"], ascending=[False, False, True]
    ).reset_index(drop=True)
    queue["check"] = queue.apply(next_check, axis=1)
    queue.insert(0, "rank", queue.index + 1)
    if not sellers.index.str[:8].is_unique:
        raise ValueError("商家短 ID 存在冲突")
    queue["seller"] = queue.seller.str[:8]
    top = queue.head(10)
    print(f"\n当周 {len(sellers)} 家，达到门槛 {len(eligible)} 家，正超额 {len(queue)} 家")
    print(f"前十覆盖 {top.low.sum()}/{work.bad.sum()} 条差评，涉及 {top.rated.sum()} 单")
    print(top.round(2).to_string(index=False))

    # 仅在一个订单对应一种商品时定位 SKU，避免把整单差评重复归给多个商品。
    one = work.dropna(subset=["single_product"])
    sku = one.groupby(["seller", "single_product"]).agg(
        rated=("bad", "size"), low=("bad", "sum"), late_low=("late_bad", "sum")
    ).reset_index()
    sku["on_time_low"] = sku.low - sku.late_low
    sku["seller"] = sku.seller.str[:8]
    sku["single_product"] = sku.single_product.str[:8]
    print("\n准时差评集中的单商品订单\n", sku.nlargest(3, "on_time_low").to_string(index=False))
    return queue


def check_seller_mix(previous, current):
    """只取两周都有订单的商家，按前一周各商家订单量做固定权重。"""
    def stats(data):
        return data.groupby("seller").agg(n=("bad", "size"), late=("late", "mean"))

    shared = stats(previous).join(stats(current), how="inner", lsuffix="_0", rsuffix="_1")
    volume = pd.cut(shared.n_0, [0, 4, 9, np.inf], labels=["1-4", "5-9", "10+"])
    groups = list(shared.groupby(volume, observed=True)) + [("合计", shared)]
    print("\n上周单量分层 | 共同商家 | 两周样本量 | 固定商家权重后的延迟率")
    for label, group in groups:
        rates = np.average(group[["late_0", "late_1"]], axis=0, weights=group.n_0)
        print(f"{label} | {len(group)} | {group.n_0.sum()} / {group.n_1.sum()} "
              f"| {rates[0]:.2%} → {rates[1]:.2%}")


def diagnostics(rated, target, previous, current):
    history = rated[(rated.week_start >= target - 4 * WEEK) & (rated.week_start < target)]
    print(f"\n此前四周合并差评率 {history.bad.sum()}/{len(history)} = {history.bad.mean():.2%}")
    for frame in (previous, current):
        after = frame[frame.before_delivery == 0]
        print(f"{frame.week_start.iat[0].date()}   首评差评率 {frame.first_score.le(2).mean():.2%} "
              f" 一星率 {frame.score.eq(1).mean():.2%}   送达后评分 {after.bad.sum()}/{len(after)}"
              f" = {after.bad.mean():.2%}   超期交运率 {frame.handoff_late.mean():.2%}")
    check_seller_mix(previous, current)
    both = pd.concat([previous, current])
    region = both.groupby(["destination", "week_start"]).agg(
        n=("bad", "size"), delayed=("late", "sum"), transit_median=("transit_days", "median")
    ).unstack()
    extra = region.delayed[target].fillna(0) - region.delayed[target - WEEK].fillna(0)
    print("\n延迟单数增量最大的三个收货州\n",
          region.loc[extra.nlargest(3).index].to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Kaggle 原始 ZIP 文件")
    parser.add_argument("--out", type=Path, default=HERE / "results", help="汇总结果目录")
    args = parser.parse_args()
    delivered, rated = load_orders(args.archive)
    trend, target = find_spike(delivered, rated)
    previous = rated[rated.week_start == target - WEEK].copy()
    current = rated[rated.week_start == target].copy()

    # 固定上周单量最大的十个品类，其余并入同一组，两周共用分组规则。
    large = previous.groupby("category").size().nlargest(10).index
    for frame in (previous, current):
        frame["segment"] = frame.category.where(frame.category.isin(large), "other")
    breakdown = decompose(previous, current)
    queue = rank_sellers(current)
    diagnostics(rated, target, previous, current)
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {"weekly": trend.reset_index(), "categories": breakdown.reset_index(), "sellers": queue}
    for name, table in outputs.items():
        table.to_csv(args.out / f"{name}.csv", index=False, float_format="%.8f", encoding="utf-8-sig")


if __name__ == "__main__":
    main()
