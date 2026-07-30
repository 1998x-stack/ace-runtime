# Agentic Context Engineering：Context 如何变成“可学习 Playbook”

论文全名是 **《Agentic Context Engineering: Evolving Contexts for Self-Improving Language Models》**，由 Stanford、SambaNova 和 UC Berkeley 等机构研究者提出，已发表于 ICLR 2026。ACE 的核心不是训练一个新模型，而是让固定模型通过不断修改自己的外部 Context，在任务执行过程中积累策略、错误模式、工具知识和领域规则。([arXiv][1])

可以用一个公式概括：

[
\boxed{
\text{固定模型}
+
\text{持续演化的 Playbook}
=====================

\text{可积累经验的 Agent}
}
]

ACE 所说的“学习”，主要发生在 Context 中，而不是模型参数中：

[
\theta_{t+1}=\theta_t
]

[
P_{t+1}
=======

\operatorname{Update}
\left(
P_t,\text{trajectory}_t,\text{feedback}_t
\right)
]

其中：

* (\theta)：模型权重，保持不变；
* (P_t)：第 (t) 轮的 Playbook；
* trajectory：Agent 的执行轨迹；
* feedback：测试、环境、答案或用户反馈。

---

# 一、ACE 解决的核心问题是什么？

## 1. 普通 LLM Agent 不会真正积累经验

假设一个 Coding Agent 第一次调用分页 API 时写了：

```python
for page in range(10):
    results.extend(fetch(page))
```

结果真实数据有 23 页，任务失败。

普通 Agent 在当前会话中可能通过错误日志改正：

```python
page = 0
while True:
    items = fetch(page)
    if not items:
        break
    results.extend(items)
    page += 1
```

但下一个会话开始时，它往往又会犯同样的错误。

因为这次经验只存在于：

* 临时对话历史；
* 当前推理轨迹；
* 已经被压缩的摘要；
* 或者完全被清除的上下文。

ACE 要解决的是：

> 如何将一次任务的具体经验，转化为以后任务可复用的操作规则？

例如，将上面的失败转化成 Playbook 条目：

```text
[pagination-00017] helpful=6 harmful=0

对于分页 API，不要使用固定页数上限。
应持续请求，直到 API 返回空列表、null 或明确的结束标记。
```

以后所有涉及分页的任务都可以复用这条经验。

---

## 2. 传统 Context Adaptation 有两个结构性缺陷

### 缺陷一：Brevity Bias，简洁偏见

许多 Prompt 优化算法倾向于生成越来越短、越来越通用的指令，例如：

```text
认真阅读问题。
逐步推理。
检查最终答案。
```

这种 Prompt 看起来简洁，但无法保存真正有价值的领域知识，例如：

```text
Phone API 是联系人关系的权威数据源；
不要根据转账备注猜测谁是室友。

Spotify API 返回分页结果；
需要一直遍历到空页，而不是固定读取 10 页。

执行删除操作前，先查询并保存对象 ID；
删除后再次查询验证对象确实不存在。
```

ACE 认为，对于复杂 Agent，“更短”不等于“更好”。很多任务需要保存大量局部、具体、条件化的经验，而不是把经验压缩成几个抽象原则。([arXiv][1])

---

### 缺陷二：Context Collapse，上下文坍缩

一种常见 Memory 更新方式是：

```text
旧记忆 + 新轨迹
        ↓
让 LLM 重新总结全部内容
        ↓
新记忆
```

形式上是：

[
P_{t+1}
=======

LLM_Rewrite(P_t,E_t)
]

问题是，每一次完整重写都可能丢失信息。

论文在 AppWorld 上观察到一个典型案例：

* 第 60 步，Context 有 18,282 Token，准确率为 66.7；
* 下一步完整重写后，Context 突然缩减为 122 Token；
* 准确率下降到 57.1；
* 甚至低于不用适应机制时的 63.7。

这不是简单的 Token 截断，而是模型在重写时主动把复杂知识压成了极短摘要。([arXiv][2])

因此，ACE 的关键设计判断是：

[
\boxed{
不要让 LLM 每次重新生成整个记忆
}
]

而应该：

[
\boxed{
让 LLM 只提出局部修改，再由确定性程序合并
}
]

---

# 二、什么是 ACE 的 Playbook？

Playbook 不是普通 Prompt，也不是原始对话历史。

它更接近一种：

> 结构化、可版本化、可统计、可增量更新的“Agent 操作手册”。

论文给出的 Playbook 可以包含：

```text
STRATEGIES AND HARD RULES
策略与硬规则

USEFUL CODE SNIPPETS AND TEMPLATES
代码片段与模板

TROUBLESHOOTING AND PITFALLS
故障排查与常见陷阱

FORMULAS AND CALCULATIONS
公式与计算规则

VERIFICATION CHECKLIST
结果验证清单
```

论文展示的 AppWorld Playbook 中，同时保存了：

* 身份解析的权威数据源规则；
* 可直接使用的代码模板；
* 身份验证失败时的排查流程；
* API 参数和返回结构；
* 常见错误及其规避方式。([arXiv][2])

---

## 1. Playbook 的最小数据单元：Bullet

ACE 不把 Context 存成一大段文本，而是拆成原子化 Bullet：

```text
[str-00001] helpful=5 harmful=0
:: Always verify data types before processing
```

一个 Bullet 通常包含三部分：

| 字段                   | 作用                |
| -------------------- | ----------------- |
| 唯一 ID                | 跟踪条目、统计使用、定位更新    |
| helpful / harmful 计数 | 记录该条目在历史任务中的正负作用  |
| Content              | 可复用的策略、公式、代码或错误规则 |

官方实现中的示例结构包括策略、公式和常见错误等不同 Section，并通过 Bullet ID 记录使用情况。([GitHub][3])

更完整的工程结构可以表示为：

```json
{
  "id": "api-pagination-00017",
  "section": "api_usage",
  "content": "分页请求必须持续执行，直到返回空页或结束标记。",
  "helpful": 8,
  "harmful": 1,
  "created_at": "2026-07-30T10:00:00+08:00",
  "updated_at": "2026-07-30T10:30:00+08:00",
  "source_tasks": ["task-103", "task-118"],
  "tags": ["pagination", "api", "completeness"]
}
```

其中后四个字段是适合生产系统的扩展，不是论文要求的最小格式。

---

## 2. 为什么一定要有 ID？

没有 ID 时，Agent 只能说：

```text
之前关于分页的规则可能有问题。
```

有了 ID，系统可以精确记录：

```json
{
  "bullet_id": "api-pagination-00017",
  "tag": "harmful"
}
```

或者：

```json
{
  "bullet_id": "api-pagination-00017",
  "tag": "helpful"
}
```

这让 Context 更新从模糊自然语言改写，转变为接近数据库的操作：

[
\text{Unstructured Rewrite}
\rightarrow
\text{Item-level CRUD}
]

也使系统可以回答：

* 哪条规则被使用了？
* 哪条规则经常有帮助？
* 哪条规则造成了错误？
* 哪条规则需要拆分？
* 哪些规则重复？
* 哪些规则长期没有被使用？

Generator 在执行任务时返回相关 Bullet ID；Reflector 再把这些条目标记为 helpful、harmful 或 neutral，从而形成细粒度 Credit Assignment。([arXiv][2])

---

## 3. Playbook 不只是“事实记忆”

ACE Playbook 主要保存的是程序性知识，而不只是事实。

### 事实型记忆

```text
某个 API 的字段叫 transaction_id。
```

### 程序型记忆

```text
删除交易记录前，先查询 transaction_id；
删除后再次查询，验证记录已经不存在。
```

### 诊断型记忆

```text
如果 API 调用成功但测试失败，优先检查：
1. 是否只读取了第一页；
2. 是否用了错误的数据源；
3. 是否把对象 ID 当成完整对象；
4. 时间范围是否包含边界日期。
```

### 策略型记忆

```text
涉及身份关系时，应优先查询联系人系统，
而不是从交易备注或名字相似度推测关系。
```

这也是“Playbook”比“Knowledge Base”更准确的原因：

> Knowledge Base 告诉 Agent 世界是什么；
> Playbook 告诉 Agent 遇到特定情况应该怎么做。

---

# 三、Generator–Reflector–Curator 三角色架构

ACE 将一次 Context 学习拆成三个角色：

[
\text{Generator}
\rightarrow
\text{Reflector}
\rightarrow
\text{Curator}
\rightarrow
\text{Playbook Update}
]

论文特意分离三个角色，是为了避免一个模型调用同时承担：

* 解决任务；
* 判断结果；
* 总结经验；
* 编辑记忆；
* 去重；
* 控制长度。

职责过多会导致模型更容易：

* 把任务答案直接写进记忆；
* 只总结表面错误；
* 产生重复条目；
* 删除旧知识；
* 把局部案例错误泛化。

ACE 的完整信息流如下。([arXiv][2])

---

## 1. Generator：使用 Playbook 完成任务

输入：

```text
当前问题
+ 当前环境
+ 当前 Playbook
```

输出：

```text
任务执行轨迹
+ 使用过的 Bullet ID
+ 最终答案或动作
```

形式化表示：

[
(\tau_t,y_t,U_t)
================

G(q_t,e_t,P_t)
]

其中：

* (q_t)：当前任务；
* (e_t)：环境状态；
* (P_t)：Playbook；
* (\tau_t)：推理和工具执行轨迹；
* (y_t)：最终结果；
* (U_t)：本次使用的 Bullet 集合。

在金融任务的官方 Prompt 中，Generator 被要求返回与答案相关的 Bullet ID，以便后续 Reflector 分析每条规则是否发挥了作用。([arXiv][2])

### Generator 的核心责任

它不是更新记忆，而是产生真实经验：

```text
Playbook 中的规则
        ↓
用于一次具体任务
        ↓
得到成功、失败和执行反馈
```

没有真实执行，就没有可信的学习信号。

---

## 2. Reflector：从结果中提取因果经验

Reflector 输入：

```text
任务
+ Generator 轨迹
+ 最终结果
+ 环境反馈
+ 测试报告
+ 可选 Ground Truth
+ 本次使用过的 Playbook 条目
```

输出：

```text
错误发生在哪里
根本原因是什么
正确方法是什么
应该记住什么
哪些 Bullet 有帮助或有害
```

可以表示为：

[
R_t
===

R(q_t,\tau_t,y_t,f_t,U_t)
]

其中 (f_t) 是执行器、测试、用户或环境提供的反馈。

论文的 Reflector 特别强调：

> 不只描述“任务失败”，而要识别失败机制。

例如：

```text
表面错误：
最终金额错误。

错误位置：
漏掉了多数室友相关交易。

根本原因：
Agent 从交易备注猜测“室友”，没有查询联系人关系。

正确方法：
联系人系统是关系信息的权威来源。

可复用经验：
涉及人物关系时，先从权威联系人数据源解析身份，
再使用邮箱、电话或用户 ID 关联交易。
```

论文 AppWorld 示例正是通过比较失败轨迹、测试报告和参考实现，将“金额计算错误”追踪为“身份解析数据源错误”。([arXiv][2])

---

## 3. 为什么 Reflector 不能和 Curator 合并？

假设直接让一个模型执行：

```text
阅读失败轨迹，然后更新 Playbook。
```

模型很容易直接写出：

```text
以后要更加仔细。
```

或者：

```text
正确答案是 1068。
```

前者太泛，后者只是记住训练样本答案。

Reflector 单独存在的价值是先完成：

[
\text{Observation}
\rightarrow
\text{Diagnosis}
\rightarrow
\text{Root Cause}
\rightarrow
\text{Generalizable Lesson}
]

Curator 再负责：

[
\text{Lesson}
\rightarrow
\text{Structured Memory Operation}
]

这是一种典型的 Separation of Concerns：

* Reflector 负责判断；
* Curator 负责知识治理。

消融实验显示，移除 Reflector 后，AppWorld 离线平均成绩从完整 ACE 的 59.4 降到 55.1；只加入 Reflector、但不使用多轮训练时为 56.8，说明独立反思和多轮累积都贡献了性能。([arXiv][2])

---

## 4. Curator：把经验变成 Playbook Delta

Curator 输入：

```text
当前 Playbook
+ Reflector 提炼出的经验
+ 当前任务背景
+ Playbook Token 预算
+ 当前训练进度
```

输出的不是一份完整 Playbook，而是局部操作：

```json
{
  "operations": [
    {
      "type": "ADD",
      "section": "api_usage",
      "content": "分页请求应持续执行，直到返回空结果或结束标记。"
    }
  ]
}
```

论文公开的 Curator Prompt 明确要求：

* 只添加当前 Playbook 缺失的新知识；
* 避免重复；
* 不重新生成整个 Playbook；
* 每条内容必须具体、可执行；
* 没有新增知识时返回空操作。([arXiv][2])

然后由非 LLM 程序执行：

```text
分配新 ID
更新 helpful/harmful 计数
合并 Delta
语义去重
必要时剪枝
写入新版本
```

这一步非常关键：

[
P_{t+1}
=======

\operatorname{DeterministicMerge}(P_t,\Delta_t)
]

而不是：

[
P_{t+1}
=======

LLM(P_t,\Delta_t)
]

论文强调，Delta 可以并行生成，最终通过轻量级、确定性的非 LLM 逻辑合并，从而减少完整重写带来的波动、延迟和信息损失。([arXiv][1])

---

# 四、完整的 ACE 学习循环

完整过程可以写成：

```text
1. Generator 读取任务和 Playbook
2. Generator 执行任务并记录使用的 Bullet
3. 环境或 Evaluator 返回结果
4. Reflector 分析成功、失败和根因
5. Reflector 标记相关 Bullet
6. Curator 提出局部 Delta
7. 程序确定性地合并 Delta
8. 去重、更新计数、必要时剪枝
9. 下一任务使用更新后的 Playbook
```

形式化表达：

[
(\tau_t,y_t,U_t)
================

G(q_t,P_t)
]

[
f_t
===

E(q_t,y_t,\tau_t)
]

[
r_t
===

R(q_t,\tau_t,y_t,f_t,U_t)
]

[
\Delta_t
========

C(P_t,r_t)
]

[
P_{t+1}
=======

M(P_t,\Delta_t)
]

其中：

* (G)：Generator；
* (E)：环境或 Evaluator；
* (R)：Reflector；
* (C)：Curator；
* (M)：确定性合并器。

这就是 ACE 的“学习算法”。

它没有反向传播，也没有更新参数；但它有：

* 经验采集；
* 反馈；
* Credit Assignment；
* 状态更新；
* 策略复用；
* 性能评测。

因此可以被视为一种外部、语言化、可解释的学习机制。

---

# 五、Incremental Delta Update 为什么重要？

## 1. 信息守恒

完整重写：

```text
P0 → 重写 → P1 → 重写 → P2 → 重写 → P3
```

每一次都可能压缩或误删旧信息：

[
I(P_{t+1}) < I(P_t)+I(E_t)
]

Delta 更新则是：

```text
P0 + Δ1 + Δ2 + Δ3
```

只有明确的局部操作改变原状态：

[
P_{t+1}=P_t\oplus\Delta_t
]

旧知识默认保留，除非系统明确决定：

* 合并；
* 标记有害；
* 删除；
* 或因 Token 预算进行剪枝。

这相当于软件工程中的 Patch，而不是每次重新生成整个代码库。

---

## 2. 修改可以归因

假设更新后性能下降。

完整重写中，很难知道：

* 哪句话被删了；
* 哪条规则被改写了；
* 哪个抽象导致退化。

Delta 更新中可以直接检查：

```json
{
  "run_id": "run-021",
  "added": ["api-00019"],
  "updated": ["strategy-00004"],
  "pruned": ["mistake-00002"]
}
```

于是可以进行：

* 回滚；
* A/B Test；
* 影响分析；
* Bullet 级评测。

---

## 3. 更新成本更低

完整重写需要每次读取和生成全部 Context：

[
Cost_{\text{rewrite}}
\approx O(|P_t|)
]

Delta 更新只生成少量条目：

[
Cost_{\text{delta}}
\approx O(|\Delta_t|)
]

论文报告，在 AppWorld 离线适应中，ACE 相比 GEPA：

* 适应延迟降低 82.3%；
* Rollout 数量降低 75.1%。

在 FiNER 在线适应中，相比 Dynamic Cheatsheet：

* 延迟降低 91.5%；
* Token 成本降低 83.6%。([arXiv][2])

这里有一个重要区分：

> ACE 的 Playbook 最终可能更长，但更新它的成本更低。

推理时较长 Playbook 可能增加输入 Token，但稳定前缀可以利用 KV Cache；论文也指出，丰富 Context 的原始 Token 更多，不一定按同比例转化成服务成本。([arXiv][2])

---

# 六、Grow-and-Refine：为什么不是无限追加？

只追加也会产生问题：

```text
规则 A：分页直到返回空列表。
规则 B：分页直到没有下一页。
规则 C：不要固定读取 10 页。
规则 D：持续增加 page_index。
```

这些规则语义高度重叠。

因此 ACE 采用 Grow-and-Refine：

## Grow

遇到新的、有价值的经验时添加 Bullet：

[
P_{t+1}=P_t\cup{\text{new bullet}}
]

## Refine

周期性或超过预算时进行：

* 语义去重；
* 合并相似规则；
* 更新 helpful/harmful 计数；
* 清理重复内容；
* 剪掉持续有害或低价值条目。

论文使用语义 Embedding 比较 Bullet 相似度；Refine 可以每轮主动执行，也可以等 Context 超过窗口或预算时再延迟执行。([arXiv][1])

官方实现暴露了 Playbook Token Budget、去重开关和相似度阈值等配置，例如 README 示例中的预算为 80,000 Token，去重阈值示例为 0.9。([GitHub][3])

---

# 七、Offline ACE 与 Online ACE

## 1. Offline Adaptation：类似“编译出系统手册”

离线模式：

```text
训练任务集
→ 多轮执行
→ 反思
→ 更新 Playbook
→ 在验证集测试
→ 保存最佳 Playbook
→ 用于测试或生产
```

形式上：

[
P^*
===

\arg\max_P
\operatorname{Score}(P,D_{\text{val}})
]

适合：

* 企业固定工作流；
* Coding Agent 项目规范；
* 财务、法律、医疗等领域 Playbook；
* 客服操作手册；
* API 使用规范；
* 工具调用规则。

离线模式可以使用 Ground Truth、测试结果或人工标签，通常能得到更高质量的反思。

---

## 2. Online Adaptation：类似运行时记忆

在线模式：

```text
第一个任务
→ 执行
→ 根据自然反馈更新 Playbook
→ 第二个任务使用新 Playbook
→ 再更新
```

即：

[
P_{t+1}
=======

\operatorname{ACE}(P_t,q_t,f_t)
]

适合：

* 长期运行的 Agent；
* 个性化助理；
* 不断出现新 API 的系统；
* 会变化的企业流程；
* 长时间科研或软件项目。

论文强调，ACE 在 AppWorld 中能够仅利用自然执行反馈，而不依赖 Ground Truth 标签取得提升；但在缺乏可靠反馈的某些金融任务上，无标签适应也可能退化，这说明反馈质量是 Context 学习的关键条件。([arXiv][2])

---

# 八、一个完整例子：Coding Agent 如何学会正确分页

假设任务是：

```text
统计用户所有 Spotify 播放列表。
```

## 第一次执行

Generator 写出：

```python
playlists = []

for page_index in range(10):
    page = spotify.get_playlists(page_index=page_index)
    playlists.extend(page)
```

代码正常运行，但测试报告：

```text
Expected: 23 playlists
Actual: 10 playlists
```

---

## Reflector 分析

不能只得到：

```text
少统计了 13 个播放列表。
```

而应得到：

```text
错误位置：
分页循环使用了固定范围。

根本原因：
Agent 把“避免无限循环”实现为固定页数上限，
但没有依据 API 返回值判断结束。

正确方法：
持续请求下一页，直到返回空列表或结束标记。

可迁移经验：
分页任务不能假定最大页数。
```

这正是论文 AppWorld Prompt 中使用的分页失败案例。([arXiv][2])

---

## Curator 生成 Delta

```json
{
  "operations": [
    {
      "type": "ADD",
      "section": "api_usage",
      "content": "处理分页 API 时，使用基于结束条件的循环，而不是固定 range 上限；持续获取下一页，直到返回空结果、null 或明确结束标记。"
    }
  ]
}
```

---

## 系统合并

```text
[api-00042] helpful=0 harmful=0
:: 处理分页 API 时，使用基于结束条件的循环……
```

---

## 后续任务

Generator 遇到：

```text
统计全部邮件
列出全部交易
查找所有联系人
遍历所有文件
```

都可以复用 `api-00042`。

若后续任务成功，Reflector 将其标记为 helpful：

```text
[api-00042] helpful=1 harmful=0
```

随着更多验证：

```text
[api-00042] helpful=14 harmful=0
```

这条规则逐渐获得较高可信度。

这就是从一次局部失败到可复用程序性知识的过程：

[
\text{Episode}
\rightarrow
\text{Diagnosis}
\rightarrow
\text{Rule}
\rightarrow
\text{Reuse}
\rightarrow
\text{Evidence accumulation}
]

---

# 九、ACE 为什么有效？

## 1. 把经验从“轨迹”转化为“规则”

原始轨迹通常非常长：

```text
任务
→ 读取 API
→ 写代码
→ 执行
→ 报错
→ 修改
→ 再执行
```

直接保存轨迹会产生大量噪声。

ACE 提取的是：

```text
在什么条件下
应该采取什么动作
为什么
如何验证
```

它实现了：

[
\text{Episodic Experience}
\rightarrow
\text{Procedural Knowledge}
]

---

## 2. 把 Memory 变成显式状态

普通聊天 Memory：

```text
模型大概记得以前发生过什么。
```

ACE Memory：

```text
可以读取
可以统计
可以引用
可以比较
可以版本化
可以删除
可以回滚
```

因此它更接近 Agent 的外部可编程状态。

---

## 3. 把“自然语言反馈”变成近似梯度

神经网络通过梯度指出参数如何调整：

[
\theta_{t+1}
============

\theta_t-\eta\nabla L
]

ACE 没有数值梯度，而是通过 Reflector 生成“文本梯度”：

```text
使用了错误数据源；
分页终止条件错误；
时间范围边界处理错误；
结果缺少验证步骤。
```

然后 Curator 将其转成 Context 更新：

[
P_{t+1}
=======

P_t+\Delta P_t
]

这与 TextGrad、Reflexion 一类自然语言反馈方法有关，但 ACE 更强调结构化状态、增量编辑和知识保留。([arXiv][1])

---

## 4. 将探索、评价和记忆治理分开

三个角色分别回答：

```text
Generator：
我该怎么完成任务？

Reflector：
这次为什么成功或失败？

Curator：
哪些经验值得成为长期规则？
```

这避免了将一次偶然失败直接写成永久硬规则。

---

# 十、实验结果说明了什么？

## 1. AppWorld Agent

以 DeepSeek-V3.1 为基础模型时：

| 方法                            | AppWorld 平均分 |
| ----------------------------- | -----------: |
| ReAct 基线                      |         42.4 |
| ReAct + ICL                   |         46.0 |
| ReAct + GEPA                  |         46.4 |
| ReAct + Dynamic Cheatsheet，在线 |         51.9 |
| ReAct + ACE，离线                |         59.4 |
| ReAct + ACE，在线                |         59.5 |

在线 ACE 相比基础 ReAct 提升约 17.1 个点；离线 ACE 提升约 17.0 个点。([arXiv][2])

这说明提升不只是来自“多给了一些示例”，而是来自对执行经验的结构化积累。

---

## 2. 金融任务

在 FiNER 与 Formula 上，DeepSeek-V3.1 基线平均约为 69.1；离线有标签 ACE 达到 81.9，平均提升 12.8 个点。无标签在线适应的结果取决于任务反馈质量：Formula 上仍有明显提升，但 FiNER 在缺乏可靠反馈时可能下降。([arXiv][2])

这个结果说明：

[
\boxed{
ACE 的上限不仅由模型决定，也由 Evaluator 决定
}
]

错误反馈会产生错误反思，错误反思会污染 Playbook。

---

## 3. 跨模型结果

附录还在 GPT-OSS-120B、GPT-5.1 和 Llama-3.3-70B-Instruct 等模型上测试 ACE，并观察到相对各自基础模型的提升；例如 GPT-5.1 在 AppWorld 在线 ACE 设置下，平均分从 54.2 提升到 65.8。([arXiv][2])

这表明 ACE 不是完全绑定某一个模型，但不同模型能从同一机制中获益多少仍有差异。

---

# 十一、ACE 与其他技术到底有什么区别？

| 方法                   | 学习对象         | 保存什么        | 主要风险    |
| -------------------- | ------------ | ----------- | ------- |
| Prompt Engineering   | 单次指令         | 人工规则        | 静态、难积累  |
| Prompt Optimization  | 整体 Prompt    | 优化后的指令      | 简洁偏见    |
| Conversation Summary | 历史摘要         | 压缩事件        | 信息逐轮丢失  |
| RAG                  | 外部知识         | 文档事实        | 不一定形成策略 |
| Agent Memory         | 历史或经验        | 事件、事实、摘要    | 容易重复与污染 |
| Fine-tuning          | 模型权重         | 隐式参数知识      | 成本高、难解释 |
| ACE                  | 结构化 Playbook | 策略、规则、错误和代码 | 依赖反馈质量  |

ACE 可以与 RAG 共存：

```text
RAG：
检索“关于这个对象的事实是什么”

ACE：
检索“处理这类问题应该采取什么策略”
```

也可以与 Fine-tuning 共存：

```text
ACE 先快速积累经验
→ 筛选稳定、高价值规则
→ 生成训练数据
→ 周期性写入模型权重
```

---

# 十二、如何工程化实现一个 ACE 风格系统？

## 1. 推荐目录

```text
ace_runtime/
├── playbook/
│   ├── active.jsonl
│   ├── versions/
│   ├── embeddings/
│   └── usage_stats.json
├── trajectories/
├── feedback/
├── reflections/
├── deltas/
├── rejected_deltas/
├── evaluation/
└── prompts/
    ├── generator.md
    ├── reflector.md
    └── curator.md
```

---

## 2. 推荐 Bullet Schema

```python
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PlaybookBullet:
    id: str
    section: str
    content: str

    helpful: int = 0
    harmful: int = 0
    neutral: int = 0

    task_types: list[str] = field(default_factory=list)
    source_run_ids: list[str] = field(default_factory=list)

    created_at: str = field(
        default_factory=lambda: datetime.utcnow().isoformat()
    )
    updated_at: str = field(
        default_factory=lambda: datetime.utcnow().isoformat()
    )

    @property
    def reliability(self) -> float:
        total = self.helpful + self.harmful
        if total == 0:
            return 0.5
        return (self.helpful + 1) / (total + 2)
```

用平滑后的可靠度而不是简单比例，可以避免一个只成功过一次的 Bullet 立即获得 100% 可信度。

---

## 3. 最小可运行循环

```python
def ace_step(
    task,
    playbook,
    generator,
    reflector,
    curator,
    evaluator,
):
    selected = retrieve_relevant_bullets(task, playbook)

    result = generator.run(
        task=task,
        playbook=selected,
    )

    feedback = evaluator.evaluate(
        task=task,
        result=result,
    )

    reflection = reflector.run(
        task=task,
        trajectory=result.trajectory,
        answer=result.answer,
        feedback=feedback,
        used_bullets=result.used_bullet_ids,
    )

    update_usage_stats(
        playbook=playbook,
        bullet_tags=reflection.bullet_tags,
    )

    delta = curator.run(
        task=task,
        reflection=reflection,
        playbook=playbook,
    )

    validated_delta = validate_delta(
        delta=delta,
        playbook=playbook,
    )

    new_playbook = deterministic_merge(
        playbook=playbook,
        delta=validated_delta,
    )

    new_playbook = semantic_deduplicate(new_playbook)

    return result, reflection, new_playbook
```

---

## 4. Curator 不能直接获得无限写权限

生产系统中建议增加几道 Gate：

```text
Gate 1：Schema 校验
Gate 2：重复检测
Gate 3：敏感信息清理
Gate 4：规则泛化程度检查
Gate 5：回归评测
Gate 6：高风险规则人工审批
```

例如，Curator 生成：

```text
所有 API 最多调用 3 次。
```

这可能来自某个偶然任务，不应直接进入全局 Playbook。

更好的条目是：

```text
对于可能产生副作用的 API，重试前先检查上一次调用是否已生效，
避免重复创建、重复支付或重复发送。
```

---

# 十三、ACE 最容易失败的地方

## 1. 错误反馈污染 Playbook

如果 Evaluator 错误地认为正确答案失败，Reflector 就会提炼错误经验。

链式污染为：

[
\text{Bad Feedback}
\rightarrow
\text{Bad Reflection}
\rightarrow
\text{Bad Rule}
\rightarrow
\text{Future Failures}
]

因此应保存：

* 原始证据；
* Evaluator 置信度；
* 来源任务；
* 支持与反对次数；
* 修改历史。

---

## 2. 过度泛化

一次任务中：

```text
Phone API 是联系人关系的权威来源。
```

不能泛化成：

```text
所有身份信息都必须从 Phone API 获取。
```

因为其他系统中可能应使用：

* CRM；
* 用户目录；
* 身份认证服务；
* 数据库主键。

好的 Bullet 应保留适用条件：

```text
当任务涉及 AppWorld 中的人际关系时，
Phone 联系人系统是优先权威数据源。
```

---

## 3. Playbook 过度增长

即使长上下文模型能容纳大量信息，也会出现：

* 检索噪声；
* 注意力稀释；
* 相互冲突；
* 推理成本增加；
* 规则选择困难。

因此生产系统最好增加：

[
\text{Utility}
==============

\alpha\cdot\text{helpfulness}
-\beta\cdot\text{harmfulness}
+\gamma\cdot\text{recency}
+\delta\cdot\text{coverage}
-\lambda\cdot\text{redundancy}
]

根据 Utility 决定：

* 保留；
* 降级；
* 归档；
* 合并；
* 删除。

---

## 4. 条目之间可能冲突

例如：

```text
规则 A：执行前始终读取完整 API 文档。
规则 B：为降低延迟，不要重复读取已经缓存的 API 文档。
```

它们并非必然矛盾，但需要条件化：

```text
首次使用 API 或版本变化时读取完整文档；
同一会话内版本未变时允许使用已验证缓存。
```

因此更成熟的 Playbook 需要支持：

* scope；
* precondition；
* exception；
* priority；
* conflict group。

---

# 十四、这篇论文真正可累积的 Know-How

ACE 最值得沉淀的不是三 Agent 这个表面结构，而是以下设计原则：

### 1. Context 应该被视为状态，而不是字符串

```text
错误：
prompt = prompt + new_summary

正确：
playbook = apply_operations(playbook, delta)
```

### 2. 经验必须原子化

一条 Bullet 只表达一个可验证原则，避免把十条规则塞进一大段文字。

### 3. 使用情况必须可追踪

Generator 必须报告使用了哪些规则，否则无法做细粒度归因。

### 4. 反思和写入必须分离

先诊断，再决定是否进入长期知识库。

### 5. LLM 负责提出修改，程序负责执行修改

LLM 输出 Delta，确定性代码负责：

* ID；
* 合并；
* 计数；
* 去重；
* 版本；
* 回滚。

### 6. 成功经验和失败经验都要学习

只从失败学习会使 Playbook 充满禁止事项；成功案例能提炼：

* 有效顺序；
* 好的工具组合；
* 可复用代码；
* 验证模板。

### 7. Context 学习依赖强反馈

没有可靠测试、环境状态或用户评价时，自动 Context 演化可能把模型自己的猜测循环放大。

---

# 十五、最终理解

ACE 并不是简单地说：

```text
让 Agent 记住以前发生过什么。
```

它提出的是一个更严格的学习闭环：

[
\boxed{
\text{执行}
\rightarrow
\text{获得真实反馈}
\rightarrow
\text{分析根因}
\rightarrow
\text{提炼可迁移经验}
\rightarrow
\text{局部更新结构化 Playbook}
\rightarrow
\text{在未来任务中验证}
}
]

因此，Playbook 可以被理解为 Agent 的一种“外部可解释参数”。

神经网络参数是：

```text
不可直接阅读
通过梯度更新
知识分布在权重中
```

ACE Playbook 是：

```text
可以阅读和编辑
通过语言反馈与 Delta 更新
知识以显式规则存在
```

最核心的公式可以写成：

[
\boxed{
\text{ACE}
==========

\text{Structured Memory}
+
\text{Execution Feedback}
+
\text{Credit Assignment}
+
\text{Incremental Updates}
+
\text{Knowledge Governance}
}
]

真正的创新不只是“增加一个反思 Agent”，而是把 Context 从一次性的 Prompt，转化为一个具有 **数据结构、更新协议、质量统计、版本历史和学习循环** 的长期知识系统。

[1]: https://arxiv.org/abs/2510.04618 "https://arxiv.org/abs/2510.04618"
[2]: https://arxiv.org/pdf/2510.04618 "https://arxiv.org/pdf/2510.04618"
[3]: https://github.com/ace-agent/ace "https://github.com/ace-agent/ace"

