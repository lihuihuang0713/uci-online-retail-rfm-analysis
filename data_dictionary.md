# 数据字典与清洗规则

## 原始字段

| 字段 | 含义 | 类型 | 处理方式 |
|---|---|---|---|
| InvoiceNo | 订单编号 | string | 以 C 开头的记录视为取消订单并删除 |
| StockCode | 商品编码 | string | 保留 |
| Description | 商品描述 | string | 不作为客户建模主键 |
| Quantity | 购买数量 | integer | 删除小于等于 0 的记录 |
| InvoiceDate | 订单时间 | datetime | 转换为日期时间 |
| UnitPrice | 商品单价 | float | 删除小于等于 0 的记录 |
| CustomerID | 客户编号 | integer | RFM 分析中删除缺失值 |
| Country | 国家/地区 | string | 保留用于扩展分析 |

## 派生字段

- `Revenue = Quantity * UnitPrice`
- `Recency = 观察截点 - 客户最近一次购买日期`
- `Frequency = 客户有效订单数（去重 InvoiceNo）`
- `Monetary = 客户累计销售额`
- `AvgOrderValue = Monetary / Frequency`

观察截点为清洗后数据的最大订单日期加 1 天。
