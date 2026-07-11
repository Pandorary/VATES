# 股票搜索功能修复 — 技术设计方案

---

## 一、问题诊断

### 1.1 故障现象
用户在前端搜索框输入股票名称（如"天齐锂业"）或代码后点击搜索，统一弹出：
> "请求失败，请确认后端服务已启动"

影响范围：名称搜索和代码搜索全部失败，搜索功能完全不可用。这是近期新出现的回归 bug。

### 1.2 根因分析（4 个层面）

#### 层面 1（根本原因）：端口配置不一致导致请求无法到达后端

提交 `d88cfaa`（系统重构）中，`vite.config.ts` 的代理目标和 `start.bat` 的后端端口被同时从 8001 改为 8080，前端端口从 5174 改为 5170。但项目中大量文件仍引用旧端口：

| 文件 | 端口引用 | 状态 |
|------|----------|------|
| `vite.config.ts` | proxy → 8080, dev port 5170 | 已改（新端口） |
| `start.bat` 启动命令 | 后端 8080, 前端 5170 | 已改（新端口） |
| `start.bat` 清理命令 | 清理 8001 / 5173 | **未改（旧端口）** |
| `start.bat` echo 信息 | 显示 8001 / 5173 | **未改（旧端口）** |
| `restart_backend.py` | PORT = 8001 | **未改（旧端口）** |
| `run_dev.py` | port=8001 | **未改（旧端口）** |
| `settings.local.json` | 大量 8001 引用 | **未改（旧端口）** |
| `CLAUDE.md` | 后端 8001 + 前端 5174 | **未改（旧端口）** |
| `docs/frontend-pages.md` | 代理到 8001 | **未改（旧端口）** |

**实际后果**：
- 如果用户通过 `restart_backend.py` 或 IDE 启动后端 → 运行在 8001 → 但 vite proxy 指向 8080 → **所有 API 请求失败**
- 如果用户通过 `start.bat` 启动 → 后端运行在 8080 → 但 8080 是常用端口（Jenkins/Tomcat 等），极易被占用 → uvicorn 启动失败 → 新窗口一闪而过无提示

#### 层面 2：start.bat 端口清理逻辑错误

清理代码仍检查旧端口（8001/5173），新端口（8080/5170）的旧进程无法被清理。多次运行 start.bat 必然导致端口冲突，后端启动失败。

#### 层面 3：前端错误处理过于粗糙

`SearchHome.tsx` 和 `SearchClassified.tsx` 的 catch 块对所有异常显示同一文案，用户无法区分"网络不通"、"后端崩溃"、"超时"、"LLM 错误"等不同情况。

```ts
} catch {
  setError("请求失败，请确认后端服务已启动");
}
```

#### 层面 4：搜索完全依赖 LLM，无本地降级

即使输入是纯数字股票代码（如 `600519`），也必须经过 LLM 才能识别。LLM 不可用时整个搜索功能完全瘫痪。

---

## 二、修复方案架构总览

```
┌─────────────────────────────────────────────────────────────────┐
│                        三层修复架构                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  Layer 1: 端口统一 (start.bat + vite.config.ts)                   │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ • 全项目端口统一为 8001(后端) / 5174(前端)                  │  │
│  │ • start.bat: 端口清理/启动/echo 全部一致                     │  │
│  │ • start.bat: 新增启动后存活验证 (curl /api/health)          │  │
│  │ • vite.config.ts: proxy target 恢复为 8001                  │  │
│  └────────────────────────────────────────────────────────────┘  │
│                              │                                    │
│                              ▼                                    │
│  Layer 2: 搜索降级方案 (search.py)                                │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ • LLM 可用 → 正常分类流程                                   │  │
│  │ • LLM 不可用 → 本地规则降级:                                 │  │
│  │     - 6位数字 → stock (直接识别)                             │  │
│  │     - 中文名称 → 数据库查询 → 东方财富 API → stock          │  │
│  │     - 行业关键词 → 内置行业列表匹配 → industry               │  │
│  │     - 全失败 → unknown                                      │  │
│  └────────────────────────────────────────────────────────────┘  │
│                              │                                    │
│                              ▼                                    │
│  Layer 3: 前端体验优化 (SearchHome.tsx / SearchClassified.tsx)    │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ • 搜索前健康检查 (/api/health, 3秒超时)                     │  │
│  │ • 区分错误类型：网络不可达 / 超时 / 后端业务错误             │  │
│  │ • 显示针对性提示文案                                         │  │
│  │ • 处理 fallback 标记，提示"AI 暂时不可用，已用本地匹配"      │  │
│  └────────────────────────────────────────────────────────────┘  │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 三、组件/模块设计

### 3.1 启动脚本修复 (`scripts/start.bat`)

| 变更点 | 内容 |
|--------|------|
| 端口清理 | 第 11 行 `:8001` 保持不变（后端统一为 8001）；第 12 行 `:5173` → `:5174` |
| 后端启动 | 第 16 行 `--port 8080` → `--port 8001` |
| 前端启动 | 第 19 行 echo `5170` → `5174` |
| echo 信息 | 第 27 行 `8001` 不变；第 28 行 `5173` → `5174` |
| 存活验证 | **新增**：后端启动后等待 3s，curl 检查 `/api/health`，失败则输出明确错误 |

### 3.2 前端代理修复 (`frontend/vite.config.ts`)

```ts
server: {
  port: 5174,
  proxy: {
    '/api': {
      target: 'http://localhost:8001',  // 恢复原始端口
      changeOrigin: true,
    },
  },
},
```

### 3.3 后端搜索降级 (`backend/app/routers/search.py`)

新增函数 `_local_classify(query, db)`：

```
输入: query (str), db (AsyncSession)
处理流程:
  1. query 是否为 6 位纯数字 → { type: "stock", code: query, name: query }
  2. 非数字 → 数据库 stocks/stock_quotes 按名称匹配
  3. 数据库未命中 → 东方财富 search_stock_by_name API
  4. 命中 → { type: "stock", code: 结果, name: 标准化名称 }
  5. 全未命中 → 内置行业关键词列表匹配
  6. 行业匹配 → { type: "industry", name: 行业名称 }
  7. 全失败 → { type: "unknown", name: query }
```

修改 `search_classify()` 端点：
- LLM 调用失败时（第 104-106 行 except 块），改为调用 `_local_classify()` 降级
- 降级结果附带 `"fallback": True` 标记
- 记录 warning 日志

新增常量 `_BUILTIN_INDUSTRIES`：常见 A 股行业板块关键词集合（白酒、新能源、半导体、医药、银行、券商、汽车、光伏、锂电、军工、房地产、煤炭、钢铁、有色金属、电力、通信、传媒、食品饮料、家电、机械、化工、环保、交通运输、农林牧渔、建筑装饰、计算机等）

### 3.4 前端错误处理优化

#### `frontend/src/services/api.ts`
新增健康检查函数：
```ts
export function checkHealth() {
  return axios.get("/api/health", { timeout: 5000 });
}
```

#### `frontend/src/pages/SearchHome.tsx`
- `handleSearch()` 开头新增健康检查（3 秒超时），失败直接提示"后端未启动"
- catch 块按错误类型（ERR_NETWORK / ECONNABORTED / HTTP 4xx/5xx）区分处理
- 检测响应中的 `fallback` 字段，显示降级提示

#### `frontend/src/pages/SearchClassified.tsx`
- catch 块同 SearchHome，按错误类型区分处理
- 当搜索结果包含 `fallback: true` 时，在分类结果区域显示提示

---

## 四、数据流

### 正常流程（LLM 可用）
```
用户输入 → SearchHome.handleSearch()
  → 健康检查 GET /api/health (3s超时)
  → 通过 → POST /api/v1/search { query }
  → vite proxy /api → localhost:8001
  → 后端 search_classify()
    → LLM 分类 → 解析 JSON → 补全代码
    → 返回 { type, name, code, cached }
  → 前端根据 type 跳转 /classify 或显示错误
```

### 降级流程（LLM 不可用）
```
用户输入 → SearchHome.handleSearch()
  → 健康检查通过 → POST /api/v1/search { query }
  → 后端 search_classify()
    → LLM 调用失败 (Exception)
    → catch 块调用 _local_classify()
      → 6位数字? → stock
      → 数据库匹配? → stock
      → 东方财富 API? → stock
      → 行业关键词? → industry
      → unknown
    → 返回 { type, name, code, fallback: true }
  → 前端检测 fallback，显示"AI 暂时不可用，已使用本地规则匹配"
```

### 后端完全不可用
```
用户输入 → SearchHome.handleSearch()
  → 健康检查 GET /api/health → 失败(连接拒绝/超时)
  → 直接显示"后端服务未启动，请运行 scripts/start.bat"
  → 终止搜索（不发搜索请求）
```

---

## 五、API 变更

### 搜索分类 API 响应增强

**降级时新增 `fallback` 字段**：
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "type": "stock",
    "name": "天齐锂业",
    "code": "002466",
    "cached": false,
    "fallback": true
  }
}
```

`fallback` 字段仅在 LLM 不可用、使用本地规则降级时出现。前端据此显示提示。

### 健康检查（已有，无需变更）
```
GET /api/health → { "status": "ok", "app": "Vates", "version": "0.1.0" }
```

---

## 六、文件变更清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `frontend/vite.config.ts` | **修改** | proxy target 8080→8001, dev port 5170→5174 |
| `scripts/start.bat` | **修改** | (1) 端口清理修正 5173→5174；(2) 后端启动端口 8080→8001；(3) echo 信息修正；(4) 新增启动后存活验证 |
| `backend/app/routers/search.py` | **修改** | (1) 新增 `_BUILTIN_INDUSTRIES` 常量；(2) 新增 `_local_classify()` 降级函数；(3) 修改 LLM 异常处理，失败时调用降级；(4) 降级结果标记 `fallback: true` |
| `frontend/src/services/api.ts` | **修改** | 新增 `checkHealth()` 函数 |
| `frontend/src/pages/SearchHome.tsx` | **修改** | (1) 搜索前调用健康检查；(2) catch 块细化错误类型；(3) 处理 fallback 标记 |
| `frontend/src/pages/SearchClassified.tsx` | **修改** | (1) catch 块细化错误类型；(2) 处理 API 返回的 fallback 标记 |

> 无文件删除，无新增文件。

---

## 七、实现步骤

### 步骤 1：修复端口配置（vite.config.ts + start.bat）
统一全项目端口为 8001(后端) / 5174(前端)：
- `vite.config.ts`: proxy target → 8001, dev port → 5174
- `start.bat`: 清理目标修正、启动端口修正、echo 信息修正
- 新增启动后存活验证

### 步骤 2：后端搜索降级方案（search.py）
- 新增 `_BUILTIN_INDUSTRIES` 行业关键词集合
- 新增 `_local_classify()` 纯本地规则分类函数
- 修改 `search_classify()` 的 except 块，LLM 失败时降级
- 降级结果增加 `fallback: True`

### 步骤 3：前端健康检查 + 错误细化（api.ts + SearchHome.tsx + SearchClassified.tsx）
- `api.ts` 新增 `checkHealth()`
- SearchHome 搜索前先探活
- 两个页面的 catch 块按错误类型区分处理
- 处理 `fallback` 字段，显示降级提示

### 步骤 4：验证测试
- 场景 A：关闭后端 → 搜索 → 应显示"后端未启动"（非通用错误）
- 场景 B：正常启动 → 搜索 → 正常返回 LLM 分类结果
- 场景 C：无效 LLM key → 搜索 → 触发降级，返回本地规则匹配 + fallback 提示
- 场景 D：运行 start.bat → 端口清理正确 → 启动成功 → 健康检查通过
