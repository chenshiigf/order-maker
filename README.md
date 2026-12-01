# 自动订货单 / 报价单 Excel 生成器 (`auto-quote-excel`)

一个**无数据库、照片随用随弃、Docker 单容器一键部署**的外贸/批发采购制单工具。
上传现场拍摄的商品图与手写标签/价格牌照片，配合 **Gemini / ChatGPT 网页订阅**（0 额外 API 费用）或免费 Gemini API，自动拆行提取核心业务字段（重点核对 **箱数、装箱数、单价**）、自动裁剪商品实物图并居中嵌入到你的 `.xlsx` 订货单模板中。

---

## 一、快速启动（本机 Docker）

确保已启动 **Docker Desktop**，在项目根目录执行：

```bash
docker compose up -d --build
```

启动后浏览器打开：`http://localhost:8000`
同一局域网下的手机，也可直接在浏览器访问 `http://<你电脑的局域网IP>:8000` 选图上传。

---

## 二、两种使用模式（推荐默认 0 元订阅接力）

### 模式 A：订阅接力模式（默认，直接使用你已有的 Gemini / ChatGPT 网页会员）
1. 上传 1~N 张现场照片（支持 iPhone HEIC，自动纠偏并编号为 `图1、图2...`）。
2. 点击 **「1. 复制专属 Prompt」**（Gemini 默认采用原生 `box_2d` 坐标格式，实物裁剪定位最准）。
3. 把这批照片拖进 **Gemini 网页版**（或 ChatGPT），粘贴 Prompt 发送，复制它回复的 JSON 代码块。
4. 贴回本页面点 **「2. 解析并自动裁剪商品图」**，系统自动完成多品拆行与实物截图。
5. 在校对表核对 `箱数 / 装箱数 / 单价`，如有需要可点缩略图拖拽微调裁剪框或「补框」拆行，最后导出 `.xlsx`。

### 模式 B：API 全自动模式（可选，支持 Google AI Studio 免费额度）
如果想省去复制粘贴，可以去 `aistudio.google.com` 申请一个免费的 `GEMINI_API_KEY`：
1. 复制 `.env.example` 为 `.env`；
2. 填入 `GEMINI_API_KEY=你的Key`；
3. 执行 `docker compose up -d` 即可开启「一键全自动识别并裁剪」。

> 也可将 `.env` 中的 `MOCK_AI=true` 来体验无 Key 的模拟全自动演示。

---

## 三、自定义公司 / 买家 Excel 模板

- **方式 1（临时上传）**：在网页第 3 步点击「切换模板 / 配置列映射」→ 上传任意 `.xlsx` 模板，核对列映射并保存方案（保存在浏览器本地）。
- **方式 2（长期挂载）**：直接把常用 `.xlsx` 模板放入本项目的 `./templates/` 文件夹，网页端刷新即可在下拉列表中直接选择。
- **预留行与公式保护**：内置 `default_order.xlsx` 已对齐《鑫茂家居工艺（订货单）》格式（A 列留白、5~28 预留行、保留模板原货号、自动平移 `总数量`/`总金额` 公式、自动调整底部 `合计：` 行的 `SUM` 区间，并在导出时支持自动删除尾部多余空行）。

---

## 四、Docker 新手速查（结合本项目理解）

传统 Web 开发通常要在服务器装 Python、Node、配环境；Docker 把前端构建产物和 Python 运行环境打包成一个“标准化集装箱”（**镜像 Image**），运行时启动一个独立隔离的进程（**容器 Container**）。

| 常用操作 | 命令 | 说明 |
| :--- | :--- | :--- |
| 构建并后台启动 | `docker compose up -d --build` | 首次启动或改了代码后执行 |
| 仅更新 `.env` 配置重启 | `docker compose up -d` | 修改密码或 API Key 后生效 |
| 查看运行日志 | `docker compose logs -f` | 排查报错时查看后台输出（`Ctrl+C` 退出） |
| 停止并移除容器 | `docker compose down` | 停止服务（不会删除 `./templates` 里的模板） |
| 容器内运行测试 | `docker compose exec auto-quote-excel pytest -v` | 一键跑通后端单元测试与接口集成测试 |

### 部署到云服务器（极简版）
1. 在云服务器安装 Docker 和 Docker Compose。
2. 将本项目上传到服务器，新建 `.env` 并**务必设置 `ACCESS_PASSWORD=你的强密码`**（防止他人访问盗用资源）。
3. 执行 `docker compose up -d --build`。
4. 建议在云服务器上层套一层 **Nginx** 或 **Caddy**（反代到 `127.0.0.1:8000` 并开启 HTTPS），这样手机端在外面也能安全访问。
