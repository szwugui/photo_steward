# 智能图片核对助手 (Visual Photo Steward)

基于 FastAPI 与 AI Builders Space Vision API 的本地图片自动分类与核对网页应用。

## 支持的图片类型与核对逻辑

1. **消费小票 (`receipt`)**：提取商品明细、税费/小费/折扣与小票总计，并在后端使用 `Decimal` 进行确定性金额复核。
2. **上线检查白板 (`whiteboard`)**：按顺序提取全部待办事项、状态（已完成 / 待处理 / 不明确）、负责人与截止时间，并输出完整性备注。
3. **活动嘉宾胸牌 (`badge`)**：提取并核对活动名称、嘉宾姓名、分享主题及补充信息。

## 本地运行（Windows PowerShell 5.1）

```powershell
# 1. 激活虚拟环境（首次使用需先创建并安装依赖）
.\.venv\Scripts\Activate.ps1

# 2. 确保 .env 已配置 AI_BUILDER_TOKEN
# 参考 .env.example

# 3. 启动服务
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开浏览器访问：http://127.0.0.1:8000

## 运行测试

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
