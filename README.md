# NetLearner

> **双厂商认证刷题平台 · 大池加权抽题 · 多题型引擎**
> Cisco CCNA/CCNP + Huawei HCIA/HCIP · 纯前端 · 数据本地私有

---

## 特点

### 1. 大池加权随机抽题

不依赖任何静态试卷。维护一个大题库池，每道题标注知识域和题型。考试时按**官方考试权重**从池中动态抽题——每次模考题都不同，但配比始终对标真实考试。

- CCNA 池：**759 题**（单选/多选/拖拽排序/拖拽匹配/填空/场景题）
- CCNA 全题库（并集）：**4204 题**，七种题型齐全，见第 6 节
- CCNP 池：310 题
- HCIA 池：472 题
- HCIP 池：521 题

### 2. 四种考试模式

| 模式 | 说明 |
|------|------|
| **水平测试** | 16 题快速摸底，仅单选+多选，适合新手评估当前水平 |
| **模拟考试** | 103 题全真模考，覆盖所有题型，120 分钟限时 |
| **错题本** | 自动收录错题，可标记掌握度，针对性重练 |
| **学习计划** | 根据水平测试结果生成 4/8/12 周专属计划，按薄弱域调整 |

### 3. 完整的题型支持

- 单选题、多选题（自动判分）
- 拖拽排序题（拖拽或上下按钮排序）
- 拖拽匹配题（下拉选择匹配）
- 填空题
- 场景题（阅读场景后回答多个子题）

### 4. 纯前端 · 数据归你

- 无需注册、无需后端、数据存浏览器本地
- 支持导出/导入，换设备不丢进度
- 部署即用（GitHub Pages / 本地 node server.js）

### 5. 双厂商统一引擎

Cisco（CCNA 200-301 / CCNP ENCOR 350-401）和 Huawei（HCIA-Datacom / HCIP-Datacom）使用同一套抽题引擎，支持按厂商筛选。

### 6. CCNA 200-301 全题库（并集 4213 题，七种题型）

把多个来源按题干归一化去重后并成一套池子 `ccna-full-pool`，**覆盖真题考试会出现的全部题型**：

| 来源 | 题量 | 说明 |
|------|------|------|
| AI 生成池 `ccna-pool` | 755 | 项目自带，含拖拽排序、配对、场景题 |
| Examtopics 公开题集 | 1205 | 单选 1039 + 多选 166，413 题带原图 |
| 鸿鹄论坛 200-301 题库 V1.1（2025.04.01） | 583 | 与公开题集重复 224 题，答案冲突 121 处按鸿鹄版采信；补 67 张 PDF 原图 |
| 课程闪卡（Udemy 2025-3，70 个 Anki 卡组） | 1729 | 转成**填空题**，答案取卡片义项 |
| Examtopics 拖拽题（`drag_drop_data` 结构化） | 97 | **配对题**，sources/targets 直接转 leftItems/rightItems，含原图 |
| 鸿鹄 PDF 拖拽题人工补录 | 10 | 题集里没有对应条目的那几道，读原图后按知识点配对（`hh010-pdf-manual`，标注推导/原卷给出） |
| Packet Tracer 实验（48 个 .pkt） | 48 | **实验题**，打开 .pkt 完成配置后自评 |

题型分布：单选 1891、多选 320、填空 1744、拖拽排序 54、配对 138、场景 18、实验 48。

| 入口 | 题量 | 题型配比 |
|------|------|----------|
| CCNA (200-301) 全题库 · 水平测试 | 20 题 | 单选 55% 多选 25% 拖拽 8% 配对 6% 填空 4% 实验 2% |
| CCNA (200-301) 全题库 · 模拟考试 | 100 题 / 120 分钟 | 单选 38% 多选 24% 拖拽 14% 配对 10% 填空 5% 场景 5% 实验 4% |

配图 492 题，存 `questions/images/`（`ccna-hh010/` PDF 抽图、`ccna-dump/` 公开题集图），浏览器懒加载。实验文件在 `assets/labs/ccna/`，题面直接给下载链接，任务清单与讲解字幕摘要随题显示。

**关于鸿鹄原版 PDF 的拖拽题**：`Answer Area` 里的槽位是空的，`Correct Answer:` 为空，即原文档不含答案；这批题改由公开题集的 `drag_drop_data`（sources/targets 结构）补齐，同一道题在题集里有完整的 target→expected 映射，转换后即为可判分的选择配对题（`ccna-dnd-match.json`，97 题去重后入库）。

导入脚本：`tools/import-examtopics-dump.py`、`tools/import-anki-flashcards.py`、`tools/import-packet-tracer-labs.py`；自检：`scripts/verify-pool-pick.js`、`scripts/test-lab.js`。

---

## 快速体验

**在线地址：** https://stevenjoe619.github.io/NetLearner/

**本地运行：**
```bash
git clone https://github.com/StevenJoe619/NetLearner.git
cd NetLearner
node server.js
# 浏览器打开 http://localhost:8080
```

---

## 技术栈

- 纯前端：HTML5 + CSS3 + JavaScript (ES6)
- 存储：localStorage
- 题库：JSON（题型/权重/域标记）
- 无需任何依赖

---

## 关于作者

一个正在备考思科认证的网络工程师，业余时间做了这个工具。

如果 NetLearner 帮到了你，欢迎点亮 ⭐，也欢迎提 Issue 或 PR。

---

## 联系方式

- **GitHub：** https://github.com/StevenJoe619
- **Gitee：** https://gitee.com/stevenjoe619
- **小红书：** [请填写你的小红书链接/ID]

---

MIT © StevenJoe619
