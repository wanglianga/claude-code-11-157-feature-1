# 学术期刊投稿与编务平台（本地虚构演示）

供**通讯作者、责任编辑、审稿人、主编**四类角色操作的学术期刊投稿与编务系统。
浏览器界面使用 **React 18 + TypeScript + Vite**，业务与持久化使用 **FastAPI + SQLAlchemy + SQLite**。
全部账号、姓名、机构、正文、图表、意见均为本地虚构数据；**不连接邮箱或论文数据库，不做自动学术评价**。

本系统实现的核心编务规则：

- 投稿保存作者实名/机构与**匿名正文**、研究方向、通讯作者；责任编辑服务端匿名扫描通过后才锁定不可变匿名稿并启动评审轮。
- 每轮绑定**一份不可变匿名稿**与**两名不同审稿人**；编辑按专业资格与**作者申报回避表**核准候选后发邀请。
- 邀约状态完整办理：待回复 / 接受 / 拒绝 / 超时 / 撤回；接受用原子占席（进程锁 + SQLite 部分唯一索引），**争最后一席与重复接受绝不会形成第三份正式任务**；已接受者退出才释放空席补人。
- 报告原件提交后**不覆写**，补充意见另留记录；**给编辑的保密意见与可发作者的意见是不同数据库列**，作者侧 DTO 从不序列化保密列与审稿人真实身份（不靠前端隐藏）。
- 本系统只采用一种意见发放协议：**每份报告经编辑审看后单独开放（逐份发放）**。先行开放不等于返修决定；作者可保存准备稿/试改，但不能提前正式提交。
- 责任编辑 only 在本轮**两份有效报告齐备**后提出接收/返修/拒稿建议；**主编确认才签发决定**，不按意见票数自动判发表。
- 正式返修须对全部必答条目逐条标记**已改位置**或说明**未采纳理由**，并回应主编最终要求；补齐后提交生成**新不可变稿与新评审轮**；旧报告永远引用旧稿，不自动算作新轮两份报告。未补齐的逐点回复可保存不可提交。
- 作者撤稿后不再接收新正式意见，未完邀约/任务关闭；退出任务的晚交明确归属并标非正规；已开放内容保留交付说明，不宣称能远程收回。
- 主编可变更责任编辑，**旧编辑对该稿的接口权限即时回收**。
- 内置**可推进模拟日历**，所有业务时间戳由模拟时钟产生，可确定性复现“第2日合并建议 → 第3日试改 → 第5日保留意见与主编裁决 → 第6日正式返修 → 第8日新轮接收”的样例时序。

---

## 一、一键启动（Docker / Compose，推荐）

仓库已包含多阶段 `Dockerfile` 与 `docker-compose.yml`（交付物要求的一键启动配置）：

```bash
# 在仓库根目录 /workspace/157
docker compose up --build
# 浏览器打开 http://localhost:8080
# 数据保存在命名卷 journal-data（容器内 /data/journal.db）；首次启动自动播种虚构样例
```

> 当前验证环境未安装 Docker CLI，因此镜像构建未在本机执行；后端与前端均已在宿主机用等价命令实际验证（见“五、已执行的验证”）。Dockerfile 语法与 Compose YAML 已校验。

停止：`docker compose down`；清空样例数据：`docker compose down -v`。

容器内 FastAPI 同时提供 API（`/api/...`）、交互式文档（`http://localhost:8080/docs`，OpenAPI 3.x，FastAPI 自带）与 React 静态资源（`/`）。

---

## 二、本地开发启动

运行时使用环境预装版本：Python 3.12（`/opt/python-3.12/bin/python3`）、Node 22 / npm 10（`/opt/node-22/bin`）。

### 1. 后端（端口 8000）

```bash
cd /workspace/157/backend
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 初始化并播种虚构数据（默认 SQLite：backend/data/journal.db）
.venv/bin/python -m app.seed --reset

# 启动 API（同时会自动托管 ../frontend/dist 构建产物，若已 build）
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# API 文档：http://127.0.0.1:8000/docs
```

### 2. 前端（开发服务器，端口 5173，代理 /api → 8000）

```bash
cd /workspace/157/frontend
/opt/node-22/bin/npm install --registry=https://registry.npmmirror.com
/opt/node-22/bin/npm run dev
# 打开 http://localhost:5173
```

### 3. 前端生产构建（可选；构建后后端 8000 即同源托管整套界面）

```bash
cd /workspace/157/frontend
/opt/node-22/bin/npm run build   # 产物在 frontend/dist
# 然后重启后端，访问 http://127.0.0.1:8000 即为完整应用
```

也可以直接运行根目录的验证脚本（自动跑后端测试 + 黄金走查 + 前端构建）：

```bash
bash /workspace/157/scripts/verify.sh
```

---

## 三、本地虚构测试账号

所有账号口令统一为 **`Demo@2026`**（登录页可点击账号一键填充）：

| 用户名 | 角色 | 姓名 | 机构 / 说明 |
| --- | --- | --- | --- |
| `linzy` | 通讯作者 | 林知远 | 星辰大学计算机学院；样例稿 J2026-001 作者 |
| `editor_chen` | 责任编辑 | 陈砚秋 | 《图情学报》编辑部；J2026-001 当前责任编辑 |
| `editor_gu` | 责任编辑 | 顾怀瑾 | 用于“责任编辑换人后权限回收”演练 |
| `chief_zhou` | 主编 | 周明衡 | 分派编辑、查阅全部报告、签发决定 |
| `rev_wang` | 审稿人 A（第2日合并派） | 王佩珊 | 临澜大学设计学院；信息可视化/图表设计 |
| `rev_li` | 审稿人 B（第5日保留派） | 李敬之 | 衡川研究院；科学计量/图表规范/信息可视化 |
| `rev_zhao` | 审稿人（拒绝补人） | 赵启铭 | 北辰大学计算机学院；人机交互/可视化评估 |
| `rev_sun` | 审稿人（作者回避表） | 孙岚 | 西江财经大学统计学院；与作者同基金项目 |
| `rev_he` | 审稿人（作者回避表） | 何静姝 | 墨川出版社；曾与作者合写教材 |

样例稿：**J2026-001《科研论文中图表的证据功能与可读性评估——基于120篇信息可视化论文的混合研究》**，
研究方向“信息可视化与学术传播”，附 `图1 概念框架`、`图2 数据流程`、`表1 图表类型分布` 清单；
初始投稿正文末尾**故意保留了一段作者身份残留**（实名/机构/邮箱/电话/基金致谢），供“匿名补正”演练。

---

## 四、推荐手工走查剧本（配合“模拟日历”页面）

登录任一账号后进入顶部 **“模拟日历 / 时间线”**，可用“跳到指定时间”推进时钟；每个动作都在对应角色工作台用**真实操作**完成，时间线与意见可见时间随之变化。

1. **第1日 · 匿名补正**（`editor_chen`）：打开 J2026-001 →「匿名检查与稿件」→“运行匿名扫描”，看到 11 处命中 →“退回补正”。
   换 `linzy` 登录 → 稿件详情出现“匿名补正”状态 → 在进度页可见当前干净正文（或直接重新粘贴/保存去掉末尾“作者信息”段的正文）→ 保存匿名补正。
   回 `editor_chen` → 扫描干净 →“检查通过 · 启动第1轮”（系统锁定 V1）。
2. **第1日 · 候选核准与回避**（`editor_chen`，「候选核准/邀约席位」）：候选表显示王佩珊/李敬之/赵启铭资格匹配；孙岚、何静姝标红“命中回避”，对其发邀请会被服务端 403 拒绝。向**王佩珊、赵启铭**发邀请。
3. **第2日 · 接受、拒绝补人、重复接受**：日历跳到 `2026-03-03T10:00`。`rev_wang` 接受（占据第1席；再点一次接受幂等，不产生新任务）；`rev_zhao` 拒绝（原因可填）。`editor_chen` 补邀 `rev_li`；`rev_li` 接受占第2席。
4. **第2日 · 首份分歧意见逐份开放**：日历跳到 `2026-03-03T11:00`。`rev_wang` 在任务页提交报告：保密栏可填任意内容（含标记），公开意见 P1 为**“建议将图1与图2合并为组合图”**（另含 P2 补绩效数据、P3 补文献）。`editor_chen` 在「报告审看/逐份发放」看到红框保密栏与蓝框公开栏 →“审看通过 · 单独开放给作者”。
   换 `linzy` →「开放意见」第2日即可见“审稿人 A”的合并建议；此时**没有决定信、没有返修包**（先行开放≠返修决定）；作者任何接口都拿不到保密栏与审稿人姓名。
5. **第3日 · 准备稿试改**：日历跳到 `2026-03-04T10:00`。`linzy` 在「准备稿」新建《第3日试改：合并图1图2》，正文写入合并方案并保存；再保存一次带说明的版本。右侧“修改轨迹”有两个不可变快照；正文版本仍只有 V1，准备稿不能提交。
6. **第5日 · 两意见分歧与主编当日裁决**：日历跳到 `2026-03-06T09:30`。`rev_li` 提交报告，P1 为**“图1是概念框架、图2是数据流程，应保留两图作对照并加交叉引用”**（另含分类型 Kappa、表注时间）。`editor_chen` 审看并开放 →「处理建议」选“返修”，理由写明合并/保留分歧。
   `chief_zhou` → 主编工作台 → J2026-001 → 看到两份报告（含保密栏）与编辑建议 → 在签发区可点“填入样例决定信”（明确**保留图1、图2、不采纳合并**并说明理由），添加 4 条最终要求 →“确认签发”（当日 11:00 时间戳）。
7. **第6日 · 正式逐点返修**：日历跳到 `2026-03-07T10:00`。`linzy` →「正式返修」看到 10 个必答项（6 条报告意见 + 4 条主编要求）。先只填两条并“保存回复草稿”，点“正式提交”会被服务端 400 拦截（未补齐/缺位置）。补齐全部条目：对**审稿人A·P1 合并建议选“未采纳”**，回复说明主编裁决与第3日试改已回退（V2 仍保留两图）；其余条目选“已修改”并填位置（如“V2 第3.1节末/图1图注/表2”）。新稿正文保持两图并可补一句分工说明与新增表2，图表清单可加 `表2` → 提交。系统生成 **V2 与第2轮（先过匿名检查门）**。
8. **第8日 · 新轮决定**：`editor_chen` 对第2轮做匿名通过 → 邀 `rev_wang`、`rev_li`（同一审稿人可跨轮，但每轮两人不同）；日历跳到 `2026-03-09T09:00`；两人分别对 V2 提交确认性新报告；编辑逐份开放并提“接收”建议；`chief_zhou` 签发接收。作者端终态为“已录用”，可见两轮共 4 份报告与两封决定信；旧轮报告的 `version_id` 始终指向 V1。

**其他必验场景**（自动化测试已覆盖，也可手工）：

- **争最后一席 / 重复接受**：测试 `tests/test_seat_race.py` 用双线程屏障并发接受同一空席，断言仅 1 人成功、落败邀约 `closed_full`、正式任务恰好 2 份。
- **拒绝补人 / 超时 / 撤回 / 退出补席 / 晚交归属**：见 `tests/test_workflow_edges.py`。
- **决定前撤稿**：作者在主编决定前撤稿 → 待回复邀约与已接受任务全部 `withdrawn(author_withdrawal)`，撤稿后编辑不能开放新意见/发邀请，被关闭任务的晚交记为非正规归属；撤稿前已开放意见保留可读并带说明。
- **责任编辑换人回收**：`chief_zhou` 把稿件改派 `editor_gu` 后，`editor_chen` 访问该稿所有编辑接口均 403、队列中消失；`editor_gu` 正常。
- **旧轮报告误挂新稿 / 匿名夹带 / 保密泄漏**：测试与黄金走查均有断言；作者角色遍历全部可访问接口（含 `/api/demo/events` 时间线）扫描保密标记与审稿人/作者真实姓名。

---

## 五、验证方式与已实际执行的验证结果

所有验证均在本容器内真实执行（Python 虚拟环境 + Node 构建），结论只记录实际跑过的命令与结果。

1. **后端自动化测试**（pytest，含并发、权限、状态机、安全隔离）：

   ```bash
   cd /workspace/157/backend
   .venv/bin/python -m pytest tests/ -q
   # 结果：13 passed（约 17s）
   ```

   覆盖：黄金剧本 73 项断言（`test_golden.py`）、最后一席并发竞争与幂等（`test_seat_race.py`）、
   超时/撤回、退出补席与晚交归属、失效已开放报告的可见性与必答项排除、决定前撤稿、
   编辑换人 403 回收、审稿人匿名视图与时间线脱敏、匿名门硬拦截、时钟不可回退。

2. **黄金样例端到端走查（ASGI TestClient，独立 SQLite）**：

   ```bash
   cd /workspace/157/backend
   .venv/bin/python ../scripts/walkthrough.py
   # 结果：总计 73 项检查，失败 0 项，退出码 0（逐日打印第1→8日操作与断言）
   ```

3. **真实 HTTP 栈走查**（uvicorn + httpx 适配，独立 8001 端口与数据库）：

   ```bash
   JOURNAL_DB_PATH=data/live_check.db .venv/bin/python -m app.seed --reset
   JOURNAL_DB_PATH=data/live_check.db .venv/bin/python -m uvicorn app.main:app --port 8001 &
   .venv/bin/python ../scripts/live_walkthrough.py http://127.0.0.1:8001
   # 结果：LIVE HTTP 走查：73 项检查，失败 0 项
   ```

4. **前端类型检查 + 生产构建**：

   ```bash
   cd /workspace/157/frontend
   /opt/node-22/bin/npm run build
   # 结果：tsc 严格检查通过；vite 构建成功
   #   dist/index.html 0.41 kB；assets/index-*.css 16.54 kB；assets/index-*.js 235.29 kB（gzip 76.26 kB）
   ```

5. **实时服务冒烟**：启动 `uvicorn app.main:app --port 8000` 后实测：
   `GET /api/health` → 200；`GET /` → 返回构建后的 `index.html`；`/assets/index-*.js` → 200；
   `POST /api/auth/login`（linzy/chief_zhou）→ 签发令牌；`GET /api/author/manuscripts`、`GET /api/chief/editors` 带令牌返回正确数据。

一键复跑上述 1、2、4：`bash /workspace/157/scripts/verify.sh`。

---

## 六、目录结构

```
/workspace/157
├── Dockerfile                  # 多阶段：node 构建 React → python 运行 FastAPI
├── docker-compose.yml          # 一键启动（宿主 8080 → 容器 8000，命名卷持久化）
├── .dockerignore / .gitignore
├── README.md
├── scripts/
│   ├── walkthrough.py          # 黄金剧本（TestClient，逐日日志 + 73 断言）
│   ├── live_walkthrough.py    # 对真实 uvicorn 的 HTTP 走查适配器
│   └── verify.sh              # 一键复跑测试/走查/前端构建
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── conftest.py             # 每测试临时 SQLite + 种子 + TestClient
│   ├── app/
│   │   ├── main.py             # FastAPI、异常处理、CORS、静态托管、启动播种
│   │   ├── config.py / database.py / constants.py / security.py / clock.py
│   │   ├── models.py           # 全部表与部分唯一索引（席位不变量）
│   │   ├── schemas.py / serializers.py / deps.py / visibility.py
│   │   ├── anonymity.py        # 身份夹带扫描（实名/机构/邮箱/电话/身份栏目）
│   │   ├── services.py         # 状态机与全部业务规则（原子占席、发放、完整性、撤稿、换人）
│   │   ├── seed.py             # 9 个虚构账号 + 样例正文/图表/回避表
│   │   ├── scenario.py         # 可复用黄金剧本驱动（73 检查）
│   │   └── routers/            # auth / demo / author / editor / reviewer / chief
│   └── tests/                 # pytest 13 个用例
└── frontend/
    ├── package.json / vite.config.ts / tsconfig.json / index.html
    └── src/
        ├── main.tsx / App.tsx / api.ts / auth.tsx / styles.css
        ├── components/         # ui.tsx（徽章/卡片/标签页/模态/useAsync）、Figures.tsx
        └── pages/             # Login、CalendarPage、AuthorDashboard/Detail、
                               # EditorDashboard/Detail、ReviewerDashboard/Detail、
                               # ChiefDashboard/ChiefWorkspace
```

## 七、安全与边界说明

- **保密隔离在服务端强制执行**：作者侧序列化器（`serializers.author_*`）只挑选公开字段；
  `confidential_note`、`reviewer_recommendation`、`editor_review_note`、审稿人真实身份不进入任何作者 DTO；
  共享时间线按角色在 `visibility.py` 二次脱敏。测试用唯一保密标记串扫描作者全部接口响应。
- **权限**：会话令牌表认证；角色依赖 + 稿件归属/当前责任编辑实时校验；换人后旧编辑立即 403。
- **数据不变量**：稿件版本与报告只增不改；每轮 `(round_id, slot_no)` 对正式任务建 SQLite 部分唯一索引，
  接受流程在每轮锁内“计数→占席”并捕获 `IntegrityError` 兜底并发。
- **时钟**：模拟时间只进不退（重置演示数据除外），所有时间戳取时钟；超时由推进时钟/显式接口清扫。
- 本系统为教学/验收用本地虚构平台：无真实邮件、无外部数据库、无任何自动评分或学术评价；
  口令与账号仅存在于本地 SQLite 种子中，不应作为任何生产配置。
