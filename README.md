# UCI Online Retail RFM Analysis

GitHub：https://github.com/lihuihuang0713/uci-online-retail-rfm-analysis

一个可复现的电商用户价值分析项目：基于 UCI Online Retail 公开订单明细，完成数据清洗、客户 RFM 建模、用户分层、可视化和运营建议。

## 项目概览

- 原始数据：541,909 条订单明细，4,372 个客户编号
- 清洗后：392,692 条有效订单明细，4,338 个客户
- 时间范围：2010-12-01 至 2011-12-09
- 分析工具：Python、Pandas、NumPy、Matplotlib、Seaborn

## 分析流程

1. **数据清洗**：删除取消订单、非正数量/单价、缺失客户编号和重复记录；将 `Quantity * UnitPrice` 计算为销售额。
2. **特征构建**：以数据集末笔交易日之后一天为观察截点，构建 Recency、Frequency、Monetary、客单价和总购买量。
3. **RFM 分层**：使用分位数评分，将客户划分为 Champions、Loyal Customers、Potential Loyalists、At Risk、Hibernating 和 Needs Attention。
4. **可视化**：分析月度销售趋势、RFM 客户分布、商品销售排名和客户价值地图。
5. **业务建议**：针对高价值客户做重点维护，对 At Risk 客户设计召回策略，对 Hibernating 客户使用低成本唤醒活动。

## 运行方式

```bash
pip install -r requirements.txt
```

从 UCI 官方页面下载 `Online Retail.xlsx`，放入 `data/` 文件夹，然后运行 Notebook：

```text
notebooks/online_retail_rfm_analysis.ipynb
```

完整输出会写入 `outputs/`，图表会写入 `images/`。

## 项目文件

- `notebooks/online_retail_rfm_analysis.ipynb`：完整分析 Notebook
- `outputs/rfm_customer_segments.csv`：客户 RFM 分层结果
- `outputs/segment_summary.csv`：分群汇总
- `outputs/monthly_sales.csv`：月度销售汇总
- `outputs/top_products.csv`：商品销售排名
- `data_dictionary.md`：字段说明和清洗规则

## 数据来源与声明

- UCI Machine Learning Repository: Online Retail Dataset
- 官方链接：https://archive.ics.uci.edu/dataset/352/online+retail
- 本项目仅用于学习和作品集展示，数据版权及使用方式以原数据源说明为准。
