# Maa_bbb 自动战斗（小黄瓜）

基于 Maa_bbb v1.13.28 的独立自动战斗模块，采用 **三线程闭环控制 + JSON 配置驱动** 的架构。支持一名主 C 和两名辅助，自动识别实战角色位置、QTE、技能状态与星之环，按角色配置执行动作并持续轮转。不修改原版任务的运行逻辑。

## 1. 系统架构

```mermaid
flowchart LR
    A[任务入口 / 配队选择] --> B[读取角色与通用 JSON]
    B --> V[视觉识别线程]
    B --> D[决策线程]
    B --> E[动作执行线程]
    V -->|最新状态| D
    D -->|动作块| E
    E -->|执行结果| D
    E --> G[游戏]
    G -->|画面反馈| V
    V --> H[HUD]
    D --> H
    E --> H
```

- **视觉识别线程**：持续截图，识别前后台角色、QTE、技能与战斗场景，发布最新状态。
- **决策线程**：管理队伍、Buff、切人和星之环状态，根据当前角色 JSON 选择动作。
- **动作执行线程**：将动作块拆为按键、长按、等待等原子操作。动作内可以局部阻塞，不阻塞其他线程的状态更新。
- **HUD**：独立显示角色状态、执行中的动作块及 JSON 时间参数对应的时间轴，不参与战斗决策。

切人采用闭环确认：记录目标角色 → QTE 就绪则切换，未就绪则尝试匹配可用的触发动作 → 普通切换兜底 → 等待视觉确认。失败时刷新角色和槽位信息并重试，直至成功或达到总超时。非战斗场景暂停出招，重新进入战斗后继续运行。

## 2. 主要文件

以下路径相对于运行目录（`mab.exe` 所在目录）。

| 文件 / 目录 | 职责 |
| --- | --- |
| `tasks/工具/自动战斗-小黄瓜.json` | 任务入口、主 C / 辅助选择、功能说明 |
| `agent/CustomFile.py`、`agent/custom/action/CucumberAutoBattle.py` | Maa 自定义动作注册与运行入口 |
| `agent/team_runtime.py` | 三线程运行管理、状态同步、动作调度 |
| `agent/team_core.py` | 配队加载、身份管理、Buff 与切人/星环决策 |
| `agent/team_vision.py` | 通用模板匹配、颜色识别与角色状态检测 |
| `agent/team_role_model.py` | 解析角色 JSON、条件匹配、动作块生成 |
| `agent/team_action_executor.py` | 原子操作、按键投递、视觉确认及等待 |
| `agent/role_profiles/` | 角色配置、角色索引、通用决策及识别参数 |
| `resource/resource_win32/pipeline/小黄瓜自动战斗.json` | Maa 识别、按键和配队配置节点 |
| `resource/resource_win32/image/cucumber-battle/` | 通用及角色专属识别素材 |
| `hud_v2.py`、`hud_bridge.py`、`hud_v2/` | HUD 数据桥、界面和显示素材 |

### 配置分层

`通用视觉识别.json` 管理通用槽位、QTE、场景和共享识别参数；`通用队伍决策.json` 管理扫描间隔、Buff 刷新阈值、切换重试等策略。角色特有的技能、形态、动作、优先级和时间则定义在各自的角色 JSON 中。

**JSON 描述做什么、何时做；通用 Python 负责如何识别和执行。** 新角色使用已有机制时，通常不需要修改通用 Python；新增识别算法、动作类型或状态机制时，才扩展对应通用模块。

## 3. 添加角色 JSON

### 第一步：建立角色配置

在 `agent/role_profiles/` 下复制最接近的现有角色作为模板，新建角色 JSON。辅助可参考 `逆命魔龙·降临！.json` 或 `时序之律者.json`，主 C 参考 `孑遗千星.json`。

| 字段 | 用途 |
| --- | --- |
| `schema`、`role_id`、`character`、`role` | 配置版本、唯一角色 ID、名称、定位 |
| `vision.identity` | 前台普攻图标和后台头像模板 |
| `vision.skill_rules` | 武器、必杀、分支等技能就绪条件 |
| `vision.scan_mode` | 主 C 通常为 `continuous`，辅助通常为 `on_switch` |
| `battle_model.qte_triggers` | 本角色可被哪些条件触发 QTE |
| `battle_model.trigger_partitions` | 本角色有哪些动作可以触发队友 QTE，及其优先级 |
| `battle_model.actions`、`timing` | 动作块和时间变量，时间单位 ms |
| `support`、`buff_rules`、`primary_buff_id` | 辅助入场等待、主要 Buff 时间及星环刷新规则 |
| `battle_model.entry_priority_action` | 辅助切人成功后优先执行的动作 |
| `battle_model.priority_rules` | 主 C 常规动作决策，按列表顺序匹配 |
| `battle_model.normal_fallback_action` | 主 C 无其他可用动作时的兜底动作 |
| `ring`、`battle_model.ring_*` | 主 C 星环规则、独立动作及开环确认 |
| `hud` | 角色显示名称、形态和技能图标映射 |

### 第二步：配置动作与 QTE

例如以下字段取自魔龙配置，节选用于说明（不是完整角色 JSON）：

```json
{
  "battle_model": {
    "qte_triggers": ["时空", "武器", "必杀"],
    "actions": {
      "weapon_trigger": {
        "steps": [
          {"op": "weapon", "wait_ref": "weapon_to_ultimate_ms"}
        ],
        "ultimate": false
      },
      "ultimate": {
        "steps": [
          {"op": "ultimate", "wait_ref": "ultimate_recover_ms"}
        ],
        "ultimate": true
      }
    },
    "trigger_partitions": {
      "武器": [
        {"action": "weapon_trigger", "priority": 2, "when": {}}
      ],
      "必杀": [
        {"action": "ultimate", "priority": 1, "when": {"ultimate": true}}
      ]
    }
  },
  "timing": {
    "weapon_to_ultimate_ms": 1395,
    "ultimate_recover_ms": 3124
  }
}
```

- `qte_triggers` 表示自己如何触发入场；`trigger_partitions` 表示自己能如何触发队友，二者不能混淆。
- 分区内数字越小优先级越高；同一动作可进入多个分区，框架会去重。
- `when: {}` 表示无额外技能就绪条件；如 `{"ultimate": true}` 则必须识别到必杀就绪。
- 动作时间统一在 `timing` 定义，通过 `wait_ref` 引用，不把毫秒数直接写入动作步骤。
- 已有原子操作：`attack`（J）、`hold_attack`（长按 J）、`weapon`（U）、`ultimate`（I）、`ring`（L）、`wait`（等待）、`wait_visual`（按配置等待视觉确认）。普通按键的时间参数是按键后的等待，长按的时间参数是按住时长。

### 第三步：准备识别素材

按 Maa 的 1280×720 截图进行标定，将新 PNG 放进 `resource/resource_win32/image/cucumber-battle/`，在角色 JSON 填写模板、ROI 和阈值。ROI 格式为 `[x, y, width, height]`。

- 常驻技能使用 `{"method": "always"}`，不需要反复识别。
- 非常驻技能按实际图标配置 `white_template`、`template`、`color_all` 或颜色指标；已有绿色掩膜模板可忽略非特征区域。
- 使用 `maa_node` 方法时，还需要在 pipeline 中登记被引用的识别节点。
- 新角色应分别测试前台、后台、技能就绪/未就绪；遇到皮肤或形态差异，可配置不同模板及识别规则，不必复制整套动作。

### 第四步：登记角色并添加选择项

1. 在 `agent/role_profiles/角色配置索引.json` 的 `main_roles` 或 `support_roles` 中添加映射，例如 `"new_support": "新辅助.json"`。键名必须与角色 JSON 的 `role_id` 一致（同角色皮肤变体例外，参考 `vita_default`）。
2. **辅助**：在 `resource/resource_win32/pipeline/小黄瓜自动战斗.json` 中复制现有辅助配队节点（如 `薇塔单测-配队-辅助-dragon`），改成 `薇塔单测-配队-辅助-new_support`，默认 `selected: false`。
3. 在 `tasks/工具/自动战斗-小黄瓜.json` 的 `薇塔单测-辅助勾选` → `cases` 中复制辅助选项，改显示名和上述节点名，通过 `pipeline_override` 设置 `selected: true`。
4. **主 C**：在相同任务文件的 `薇塔单测-主C皮肤选择` → `cases` 添加选项，通过已有 `薇塔单测-配队-主C` 节点指定 `main_role` 为索引中的选择键；并在 `hud_v2/assets/<role_id>/` 添加图标和 `manifest.json`。

辅助必须勾选两名，实际站位由视觉识别确定。旧节点名中的“薇塔单测”只是现有配置引用键，不代表仍有单角色测试任务，不宜随意重命名。

## 4. 新角色资料清单

| 辅助 | 主 C 额外需要 |
| --- | --- |
| 前后台角色识别素材 | 普攻、武器、分支、必杀的完整动作与优先级 |
| QTE 触发条件和动作分区 | 各形态、能量条、特殊技能就绪/未就绪素材 |
| 切人入场动作、按键时序和等待 | 开环识别、星环独立连招及结束条件 |
| Buff 时长、生效估算、开环刷新规则 | 普通动作与星环动作的独立 timing |
| 技能常驻或就绪/未就绪识别素材 | HUD 技能图标及形态映射 |

## 5. 测试与调试

- 先验证原稳定队伍，再换入新角色；交换角色站位，验证自动识别。
- 验证 QTE 触发、普通切换、切换失败重试、Buff 轮转、无技能时的持续战斗。
- 测试暂停/非战斗场景退出后能否重新进入战斗并继续。
- F9 保存识别样本与状态（`debug/vita-team-open/`）；F6 锁定/解锁 HUD，F5 隐藏/恢复 HUD，F10 停止任务。
- HUD「执行中」显示动作块 ID，时间轴显示 JSON 时间变量名，便于定位和校准动作。

当前模块的设计目标是持续战斗与便于扩展，Buff 仍采用入场后的时间估算，并非逐项视觉确认。新增角色的特殊机制、素材和动作时间须经实机验证。

## 6.平台兼容性

- Windows x86_64：已实机测试。
- Windows ARM64 及其他平台：暂未测试，兼容性待验证。
